"""Turns one forecast frame of a point into the sounding the API returns."""

import numpy as np
import pandas as pd
import xarray as xr

from app.api.v3.endpoints.forecast_model.sounding_indicators import (
    cloud_layers,
    freezing_levels,
    icing_layers,
    inversions,
    parcel_levels,
    wind_shear_layers,
)
from app.models.sounding import (
    Sounding,
    SoundingIndicators,
    SoundingLevel,
)
from app.models.stations import StationPosition

# Profile variables of the model that a sounding carries, besides the height `z`.
SOUNDING_VARIABLES = [
    "pressure",
    "air_temperature",
    "dew_point_temperature",
    "relative_humidity",
    "wind_speed",
    "wind_direction",
    "cloud_fraction",
    "cloud_water",
    "vertical_velocity",
    "turbulent_kinetic_energy",
]


def _column(ds: xr.Dataset, name: str) -> np.ndarray:
    """One value per model level, ground first (the model lists them top-down)."""
    return np.asarray(ds[name].squeeze().values, dtype=float).ravel()[::-1]


def build_sounding(
    ds: xr.Dataset, sounding_id: str, latitude: float, longitude: float
) -> Sounding:
    """Levels and indicators from a single-frame profile dataset holding SOUNDING_VARIABLES and `z`."""
    columns = {name: _column(ds, name) for name in ["z", *SOUNDING_VARIABLES]}
    z = columns["z"]

    levels = [
        SoundingLevel(
            z=round(float(z[i]), 1),
            **{
                name: _round(columns[name][i])
                for name in SOUNDING_VARIABLES
                if np.isfinite(columns[name][i])
            },
        )
        for i in range(len(z))
        if np.isfinite(z[i])
    ]

    indicators = SoundingIndicators(
        freezing_levels=freezing_levels(z, columns["air_temperature"]),
        inversions=inversions(z, columns["air_temperature"]),
        cloud_layers=cloud_layers(z, columns["cloud_fraction"]),
        icing_layers=icing_layers(
            z, columns["air_temperature"], columns["cloud_fraction"]
        ),
        wind_shear_layers=wind_shear_layers(
            z, columns["wind_speed"], columns["wind_direction"]
        ),
        parcel=parcel_levels(
            z,
            columns["pressure"],
            columns["air_temperature"],
            columns["dew_point_temperature"],
        ),
    )

    return Sounding(
        id=sounding_id,
        timestamp=pd.to_datetime(ds["time"].values),
        location=StationPosition(lat=round(latitude, 4), lon=round(longitude, 4)),
        levels=levels,
        indicators=indicators,
    )


def _round(value: float) -> float:
    return round(float(value), 4)
