from typing import List
import threading
import atexit
from contextlib import contextmanager
from functools import lru_cache

from app.api.v3.endpoints.forecast_model.model import (
    WeatherModel,
    compute_wind_direction,
    compute_wind_speed,
    _select_variables,
    update_history,
)
from app.models.stations import StationTimeseries

from metpy.calc import (
    relative_humidity_from_specific_humidity,
    dewpoint_from_specific_humidity,
)

# from metpy.units import units
from pyproj import CRS, Transformer

import xarray as xr
from datetime import datetime, timedelta
import numpy as np

from loguru import logger


class ModelAromeArctic(WeatherModel):
    name = "Arome Arctic"
    provider = "Norwegian Meteorological Institute"
    resolution = 2500  # in meters
    projection = {
        "grid_mapping_name": "lambert_conformal_conic",
        "standard_parallel": [77.5, 77.5],
        "longitude_of_central_meridian": -25.0,
        "latitude_of_projection_origin": 77.5,
        "earth_radius": 6371000.0,
        "proj4": "+proj=lcc +lat_0=77.5 +lon_0=-25 +lat_1=77.5 +lat_2=77.5 +no_defs +R=6.371e+06",
        "origin": {"x": 278620.94, "y": -897985.7},
    }
    variables_surface = {
        "air_temperature_2m": {
            "unit": "degC",
            "description": "Temperature at 2 meters",
            "model_variable": ["air_temperature_2m"],
            "function": lambda x, *args, **kwargs: x,
        },
        "wind_speed_10m": {
            "unit": "m/s",
            "description": "Wind speed at 10 meters",
            "model_variable": ["wind_speed"],
            "function": lambda x, *args, **kwargs: x,
        },
        "wind_direction_10m": {
            "unit": "degrees",
            "description": "Wind direction at 10 meters",
            "model_variable": ["wind_direction"],
            "function": lambda x, *args, **kwargs: x,
        },
        "surface_pressure": {
            "unit": "hPa",
            "description": "Surface pressure",
            "model_variable": ["surface_air_pressure"],
            "function": lambda x, *args, **kwargs: x,
        },
    }
    variables_profile = {
        "air_temperature": {
            "unit": "degC",
            "description": "Temperature profile",
            "model_variable": ["air_temperature_ml"],
            "function": lambda x, *args, **kwargs: x,
        },
        "wind_speed": {
            "unit": "m/s",
            "description": "Wind speed profile",
            "model_variable": ["x_wind_ml", "y_wind_ml"],
            "function": compute_wind_speed,
        },
        "wind_direction": {
            "unit": "degrees",
            "description": "Wind direction profile",
            "model_variable": ["x_wind_ml", "y_wind_ml"],
            "function": compute_wind_direction,
        },
        "dew_point_temperature": {
            "unit": "degC",
            "description": "Dew point temperature profile",
            "model_variable": [
                "air_pressure_ml",
                "air_temperature_ml",
                "specific_humidity_ml",
            ],
            "function": lambda p, t, q, *args, **kwargs: (
                dewpoint_from_specific_humidity(p, t, q)
            ),
        },
        "relative_humidity": {
            "unit": "%",
            "description": "Relative humidity profile",
            "model_variable": [
                "air_pressure_ml",
                "air_temperature_ml",
                "specific_humidity_ml",
            ],
            "function": lambda p, t, q, *args, **kwargs: (
                relative_humidity_from_specific_humidity(p, t, q)
            ),
        },
        "specific_humidity": {
            "unit": "kg/kg",
            "description": "Specific humidity profile",
            "model_variable": ["specific_humidity_ml"],
            "function": lambda x, *args, **kwargs: x,
        },
        "pressure": {
            "unit": "hPa",
            "description": "Air pressure at each model level",
            "model_variable": ["air_pressure_ml"],
            "function": lambda x, *args, **kwargs: x,
        },
        "cloud_fraction": {
            "unit": "%",
            "description": "Cloud cover profile",
            "model_variable": ["cloud_area_fraction_ml"],
            # MET labels this field "%" but stores a 0-1 fraction (checked on the live dataset).
            "function": lambda x, *args, **kwargs: x * 100,
        },
        "cloud_water": {
            "unit": "g/kg",
            "description": "Cloud liquid water and ice profile",
            "model_variable": [
                "mass_fraction_of_cloud_condensed_water_in_air_ml",
                "mass_fraction_of_cloud_ice_in_air_ml",
            ],
            "function": lambda liquid, ice, *args, **kwargs: liquid + ice,
        },
        "vertical_velocity": {
            "unit": "m/s",
            "description": "Vertical velocity profile, positive upward",
            "model_variable": ["upward_air_velocity_ml"],
            "function": lambda x, *args, **kwargs: x,
        },
        "turbulent_kinetic_energy": {
            "unit": "m^2/s^2",
            "description": "Turbulent kinetic energy profile",
            "model_variable": ["turbulent_kinetic_energy_ml"],
            "function": lambda x, *args, **kwargs: x,
        },
    }

    latitude: float = None
    longitude: float = None
    x: float = None
    y: float = None
    time: datetime = None

    ds: xr.Dataset = None  # Placeholder for the dataset, to be loaded when needed
    ds_selected: List[str] = None

    def __init__(self, longitude: float, latitude: float, time: datetime):
        self.longitude = longitude
        self.latitude = latitude
        self.time = time

        x, y = self._get_xy_from_latlon(self.latitude, self.longitude)
        x, y = self._get_close_from_xy(x, y)
        logger.debug(
            f"Converted lat/lon to x/y: ({self.latitude}, {self.longitude}) -> ({x}, {y})"
        )

        self.x = x
        self.y = y

    def get_profile(self, variable: List[str]) -> StationTimeseries:

        variables_download = _select_variables(variable, self.variables_profile)
        variable_hybrid_to_elevation = [
            "air_temperature_ml",
            "surface_air_pressure",
            "air_pressure_ml",
            "air_temperature_0m",
        ]

        variables_download = variables_download + [
            v for v in variable_hybrid_to_elevation if v not in variables_download
        ]

        ds = self._get_ds(variables_download)
        ds = self._project_hybrid_pressure_levels(ds)
        ds = self._compute_variable_functions(ds, variable)

        return ds[variable + ["z"]]

    def _sounding_downloads(self, variable: List[str]) -> List[str]:
        variables_download = _select_variables(variable, self.variables_profile)
        return variables_download + [
            v
            for v in (
                "air_temperature_ml",
                "surface_air_pressure",
                "air_pressure_ml",
                "air_temperature_0m",
            )
            if v not in variables_download
        ]

    def get_sounding(self, variable: List[str]) -> xr.Dataset:
        """Like get_profile, for the variables a sounding needs (see sounding.py)."""
        variables_download = self._sounding_downloads(variable)

        with ModelAromeArcticConnector().foreground():
            ds = self._get_ds(variables_download)
        ds = self._project_hybrid_pressure_levels(ds)
        ds = self._compute_variable_functions(ds, variable)

        return ds[variable + ["z"]]

    def prefetch_sounding(self, variable: List[str]) -> None:
        """Read the other forecast steps of this point in the background, one connection."""
        ModelAromeArcticConnector().prefetch_around(
            self.x,
            self.y,
            self.time,
            frozenset(self._model_variables(self._sounding_downloads(variable))),
        )

    def get_surface(self, variable: List[str]) -> StationTimeseries:
        variables_download = _select_variables(variable, self.variables_surface)

        ds = self._get_ds(variables_download)
        ds = self._compute_variable_functions(ds, variable)

        return ds[variable]

    def get_surface_series(
        self, variable: List[str], start: datetime, end: datetime
    ) -> xr.Dataset:
        """Surface variables at every forecast hour from start to end (inclusive), in one read."""
        variables_download = _select_variables(variable, self.variables_surface)

        ds = self._get_ds(variables_download, time_range=(start, end))
        ds = self._compute_variable_functions(ds, variable)

        return ds[variable]

    ####################################################################
    ####################################################################
    # Internal helper methods for coordinate transformation and dataset handling

    def _get_xy_from_latlon(self, lat: float, lon: float):
        """
        Convert latitude and longitude to x/y coordinates based on the Lambert Conformal Conic projection.

        Parameters:
        lat (float): Latitude in degrees
        lon (float): Longitude in degrees

        Returns:
        tuple: (x, y) coordinates in meters
        """
        model_crs = CRS.from_proj4(self.projection["proj4"])
        latlon_crs = CRS.from_epsg(4326)  # WGS84 coordinate system
        transformer = Transformer.from_crs(latlon_crs, model_crs, always_xy=True)
        x, y = transformer.transform(lon, lat)
        return x, y

    def _get_close_from_xy(self, x: float, y: float):
        """
        Given x and y coordinates, find the closest grid point coordinates based on the model's resolution and origin.
        """
        origin_x = self.projection["origin"]["x"]
        origin_y = self.projection["origin"]["y"]
        resolution = self.resolution  # 2.5 km resolution

        nx = round((x - origin_x) / resolution)
        ny = round((y - origin_y) / resolution)

        x = origin_x + nx * resolution
        y = origin_y + ny * resolution

        return x, y

    @staticmethod
    def _model_variables(variables: List[str]) -> set[str]:
        """What to read from the dataset: the level pressure is built from ap, b and ps."""
        vars = set(variables)
        if "air_pressure_ml" in vars:
            vars.remove("air_pressure_ml")
            vars.update(["ap", "b", "surface_air_pressure"])
        return vars

    def _get_ds(self, variables: List[str], time_range: tuple | None = None):
        vars = self._model_variables(variables)

        logger.debug(
            f"Fetching dataset subset for variables: {vars} at x={self.x}, y={self.y}, time={self.time}"
        )

        connector = ModelAromeArcticConnector()
        if time_range:
            start, end = time_range
            subset = connector.get_subset_range(
                x=self.x, y=self.y, start=start, end=end, variables=frozenset(vars)
            )
        else:
            subset = connector.get_subset(
                x=self.x,
                y=self.y,
                time=connector.snap_time(self.time),
                variables=frozenset(vars),
            )
        ds = subset.copy()

        # This code is from the UNISACSI by Lukas Frank (MIT License)
        if "air_pressure_ml" in variables:
            ap, b, sp = xr.broadcast(ds["ap"], ds["b"], ds["surface_air_pressure"])
            ds["air_pressure_ml"] = ap + b * sp

        return update_history(
            ds, "Fetched dataset subset for variables: " + ", ".join(vars)
        )

    def _project_hybrid_pressure_levels(self, ds: xr.Dataset) -> xr.Dataset:
        """
        Reproject the hybrid pressure levels to elevation coordinates.
        """
        if "air_pressure_ml" not in ds:
            raise ValueError(
                "Surface air pressure (air_pressure_ml) is required for reprojection."
            )

        ds["z"] = xr.zeros_like(ds["air_pressure_ml"])
        ds["z"].attrs = {
            "units": "m",
            "long_name": "Height above mean sea level",
            "standard_name": "altitude",
        }

        for c, n in enumerate(range(1, len(ds["hybrid"]) + 1)):
            if c == 0:
                p_d = ds["surface_air_pressure"] / ds["air_pressure_ml"].isel(hybrid=-n)
                Tm = 0.5 * (
                    ds["air_temperature_0m"] + ds["air_temperature_ml"].isel(hybrid=-n)
                )
            else:
                p_d = ds["air_pressure_ml"].isel(hybrid=-n + 1) / ds[
                    "air_pressure_ml"
                ].isel(hybrid=-n)
                Tm = 0.5 * (
                    ds["air_temperature_ml"].isel(hybrid=-n + 1)
                    + ds["air_temperature_ml"].isel(hybrid=-n)
                )
            ds["z"][dict(hybrid=-n)] = ds["z"].isel(
                hybrid=-n + 1
            ) + 287.0 * Tm / 9.81 * np.log(p_d)

        return update_history(
            ds, "Compute the z coordinate from hybrid pressure levels"
        )

    def _compute_variable_functions(
        self, ds: xr.Dataset, variables: List[str]
    ) -> xr.Dataset:
        for var in variables:
            if (
                var in self.variables_profile
                and "function" in self.variables_profile[var]
            ):
                var_info = self.variables_profile[var]
            elif (
                var in self.variables_surface
                and "function" in self.variables_surface[var]
            ):
                var_info = self.variables_surface[var]
            else:
                continue  # No function defined for this variable, skip

            func = var_info["function"]
            model_vars = var_info["model_variable"]
            ds[var] = (
                func(
                    *[ds[v].metpy.quantify() for v in model_vars],
                    projection=self.projection,
                    latitude=self.latitude,
                    longitude=self.longitude,
                )
                .metpy.convert_units(var_info["unit"])
                .metpy.dequantify()
            )
            ds[var].attrs["description"] = var_info["description"]

        return update_history(ds, f"Computed variables: {','.join(variables)}")


class ModelAromeArcticConnector:
    _instance = None
    # RLock (not Lock): close() acquires the lock but is also called from
    # _check_inactivity(), which always runs with the lock already held by
    # the same thread. A plain Lock would deadlock in that path.
    _lock = threading.RLock()
    __endpoint__ = "https://thredds.met.no/thredds/dodsC/aromearcticlatest/archive/arome_arctic_det_2_5km_latest.nc"
    ds_grid: xr.Dataset = None
    ds: xr.Dataset = None
    _last_used = None
    _inactivity_timeout = timedelta(minutes=5)
    MAX_GRID_DISTANCE_KM = 3.6
    # Steps read ahead of a request so the timeline can be scrubbed without waiting.
    PREFETCH_STEPS = 24
    _prefetch_generation = 0
    _foreground = 0
    _idle = threading.Condition()
    _times: np.ndarray | None = None

    def __new__(cls):
        if not cls._instance:
            with cls._lock:
                if not cls._instance:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, "_initialized"):
            with self._lock:
                if not hasattr(self, "_initialized"):
                    atexit.register(self.close)
                    self._initialized = True
                    self._start_inactivity_timer()

    def _start_inactivity_timer(self):
        self._timer = threading.Timer(
            self._inactivity_timeout.total_seconds(), self._timer_callback
        )
        self._timer.daemon = True
        self._timer.start()

    def _restart_inactivity_timer(self):
        if hasattr(self, "_timer"):
            self._timer.cancel()
        self._timer = threading.Timer(
            self._inactivity_timeout.total_seconds(), self._timer_callback
        )
        self._timer.daemon = True
        self._timer.start()

    def _timer_callback(self):
        with self._lock:
            self._check_inactivity()
            still_open = self.ds is not None
        # Once the dataset has been closed there's nothing left to time out;
        # _open_dataset() restarts this chain the next time it's needed.
        if still_open:
            self._restart_inactivity_timer()

    def _check_inactivity(self):
        now = datetime.now()
        if (
            self.ds is not None
            and self._last_used is not None
            and (now - self._last_used) > self._inactivity_timeout
        ):
            logger.info(
                "Closing ModelAromeArcticConnector dataset due to inactivity..."
            )
            self.close()

    def _open_dataset(self):
        if self.ds is None:
            logger.info("Opening ModelAromeArcticConnector dataset...")
            self.ds = xr.open_dataset(self.__endpoint__)
            self._times = self.ds["time"].values
            if self.ds_grid is None:
                logger.info("Getting Static Fields")
                self.ds_grid = self.ds[["x", "y"]].load()
            # Subsets cached from a previous dataset generation (e.g. before
            # an inactivity close) may no longer reflect the newly opened
            # "latest" model run, so drop them.
            self.get_subset.cache_clear()
            self.get_subset_range.cache_clear()

        self._last_used = datetime.now()
        self._restart_inactivity_timer()

    @lru_cache(maxsize=128)
    def get_subset(
        self, x: float, y: float, time: datetime, variables: frozenset[str]
    ) -> xr.Dataset:
        variables_key = list(variables)
        with self._lock:
            self._check_inactivity()
            self._open_dataset()

            idx_x, idx_y = self.check_grid_index(x, y)

            subset = self.ds.isel(x=idx_x, y=idx_y).sel(time=time, method="nearest")[
                variables_key
            ]
            self._last_used = datetime.now()
            return subset.load()

    @lru_cache(maxsize=128)
    def get_subset_range(
        self,
        x: float,
        y: float,
        start: datetime,
        end: datetime,
        variables: frozenset[str],
    ) -> xr.Dataset:
        """Every time step from start to end at one grid point: a single OPeNDAP read."""
        with self._lock:
            self._check_inactivity()
            self._open_dataset()

            idx_x, idx_y = self.check_grid_index(x, y)

            subset = self.ds.isel(x=idx_x, y=idx_y).sel(time=slice(start, end))[
                list(variables)
            ]
            self._last_used = datetime.now()
            return subset.load()

    def _time_steps(self) -> np.ndarray:
        """The forecast steps. Once known they are read without the lock, so a request for a
        step that is already cached never waits behind a read in progress."""
        times = self._times
        if times is None:
            with self._lock:
                self._open_dataset()
                times = self._times
        return times

    def snap_time(self, time: datetime) -> datetime:
        """The forecast step nearest to `time`, so a read is cached by step, not by request."""
        times = self._time_steps()
        step = times[int(np.abs(times - np.datetime64(time)).argmin())]
        return step.astype("datetime64[ms]").astype(datetime)

    @contextmanager
    def foreground(self):
        """Mark a request someone is waiting for; prefetching pauses until it is done."""
        with self._idle:
            self._foreground += 1
        try:
            yield
        finally:
            with self._idle:
                self._foreground -= 1
                self._idle.notify_all()

    def prefetch_around(
        self,
        x: float,
        y: float,
        time: datetime,
        variables: frozenset[str],
        steps: int | None = None,
    ) -> threading.Thread:
        """Read the steps around `time` in the background, nearest first, one at a time.

        THREDDS asks clients for one connection at a time: the reads share the connector
        lock, and each waits while a foreground request is running. A later call, for
        another point or time, takes over and the older one stops at its next step.
        """
        steps = self.PREFETCH_STEPS if steps is None else steps
        times = self._time_steps()
        centre = int(np.abs(times - np.datetime64(time)).argmin())
        order = sorted(
            (i for i in range(len(times)) if i != centre),
            key=lambda i: (abs(i - centre), i < centre),  # ahead before behind
        )[:steps]
        wanted = [times[i] for i in order]

        self._prefetch_generation += 1
        generation = self._prefetch_generation

        def run():
            for step in wanted:
                with self._idle:
                    self._idle.wait_for(lambda: self._foreground == 0)
                if generation != self._prefetch_generation:
                    return
                try:
                    self.get_subset(
                        x=x,
                        y=y,
                        time=step.astype("datetime64[ms]").astype(datetime),
                        variables=variables,
                    )
                except Exception as error:  # a failed read must not kill the others
                    logger.warning(f"Prefetch of {step} failed: {error}")

        thread = threading.Thread(target=run, daemon=True, name="forecast-prefetch")
        thread.start()
        return thread

    def check_grid_index(self, x, y):
        # Find the nearest indices
        idx_x = np.argmin(np.abs(self.ds_grid.x.values - x))
        idx_y = np.argmin(np.abs(self.ds_grid.y.values - y))

        # Get the coordinates of the nearest grid point
        nearest_x = self.ds_grid.x.values[idx_x]
        nearest_y = self.ds_grid.y.values[idx_y]

        # Calculate the distance between (x, y) and the nearest grid point.
        # x/y (and the grid) are in the projection's meters, so convert to km
        # before comparing against MAX_GRID_DISTANCE_KM.
        distance_km = np.sqrt((x - nearest_x) ** 2 + (y - nearest_y) ** 2) / 1000

        # Check if the indices are within the grid bounds
        if (
            idx_x < 0
            or idx_x >= len(self.ds_grid.x.values)
            or idx_y < 0
            or idx_y >= len(self.ds_grid.y.values)
        ):
            raise ValueError("Selected index is outside the grid bounds.")

        # Check if the distance is within the allowed tolerance
        if distance_km > self.MAX_GRID_DISTANCE_KM:
            raise ValueError(
                f"The location you requested is too far from the model’s coverage area. The nearest valid point is {distance_km:.2f} km away, but the maximum allowed distance is {self.MAX_GRID_DISTANCE_KM} km. Please adjust your request to stay within the model’s grid."
            )

        return idx_x, idx_y

    def close(self):
        with self._lock:
            if hasattr(self, "_timer"):
                self._timer.cancel()
            if hasattr(self, "ds") and self.ds is not None:
                self.ds.close()
                self.ds = None
            self._times = None
