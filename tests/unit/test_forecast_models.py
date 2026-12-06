import pytest
from datetime import datetime
from app.api.v3.endpoints.forecast_model.model import (
    reproject_variable,
    compute_wind_direction,
    compute_wind_speed,
    _select_variables,
    update_history,
)
from app.models.forecast import ForecastModelInfo
import numpy as np


class TestWeatherModel:
    """Test cases for WeatherModel abstract base class."""

    def test_forecast_model_info_resolution_transform(self):
        """Test resolution transformation in ForecastModelInfo."""
        # Test integer resolution gets transformed to km
        model_info = ForecastModelInfo(
            id="test",
            name="Test Model",
            provider="Test Provider",
            resolution=2500,  # 2.5 km
        )
        assert model_info.resolution == "2.5km"

        # Test string resolution stays as is
        model_info = ForecastModelInfo(
            id="test", name="Test Model", provider="Test Provider", resolution="2.5km"
        )
        assert model_info.resolution == "2.5km"


class TestForecastModelFunctions:
    """Test cases for forecast model utility functions."""

    def test_reproject_variable_basic(self):
        """Test basic variable reprojection."""
        # Test with None projection (should return original values)
        x = np.array([1.0, 2.0])
        y = np.array([3.0, 4.0])
        result_x, result_y = reproject_variable(x, y)
        np.testing.assert_array_equal(result_x, x)
        np.testing.assert_array_equal(result_y, y)

    def test_reproject_variable_with_projection(self):
        """Test variable reprojection with projection parameters."""
        # Create a simple projection dictionary
        projection = {
            "latitude_of_projection_origin": 77.5,
            "longitude_of_central_meridian": -25.0,
        }

        x = np.array([1.0, 2.0])
        y = np.array([3.0, 4.0])

        # Test with projection but no longitude/latitude (should return original)
        result_x, result_y = reproject_variable(x, y, projection=projection)
        np.testing.assert_array_equal(result_x, x)
        np.testing.assert_array_equal(result_y, y)

    def test_compute_wind_direction(self):
        """Test wind direction computation."""
        # Test basic wind direction calculation
        # Note: metpy functions require units, so we need to use metpy.quantify
        from metpy.units import units

        # In meteorology, u is west-east (east is positive), v is south-north (north is positive)
        u = np.array([1.0, 0.0]) * units("m/s")  # East wind (270 degrees "from")
        v = np.array([0.0, 1.0]) * units("m/s")  # North wind (180 degrees "from")

        result = compute_wind_direction(u, v)
        # East wind should give 270 degrees "from", North wind should give 180 degrees "from"
        expected = np.array([270.0, 180.0])
        np.testing.assert_array_almost_equal(result, expected, decimal=5)

    def test_compute_wind_speed(self):
        """Test wind speed computation."""
        # Test basic wind speed calculation
        # Note: metpy functions require units, so we need to use metpy.quantify
        from metpy.units import units

        u = np.array([3.0, 4.0]) * units("m/s")  # 3 m/s east
        v = np.array([4.0, 3.0]) * units("m/s")  # 4 m/s north

        result = compute_wind_speed(u, v)
        # Should give 5 m/s and 5 m/s
        expected = np.array([5.0, 5.0])
        np.testing.assert_array_almost_equal(result, expected, decimal=5)

    def test_select_variables(self):
        """Test variable selection function."""
        # Create a mock variables_available dictionary
        variables_available = {
            "temp": {"model_variable": ["temperature"]},
            "wind": {"model_variable": ["u_wind", "v_wind"]},
            "pressure": {"model_variable": ["surface_pressure"]},
        }

        # Test selecting single variable
        result = _select_variables(["temp"], variables_available)
        assert result == ["temperature"]

        # Test selecting multiple variables
        result = _select_variables(["temp", "wind"], variables_available)
        assert set(result) == {"temperature", "u_wind", "v_wind"}

        # Test selecting all variables
        result = _select_variables(["temp", "wind", "pressure"], variables_available)
        assert set(result) == {"temperature", "u_wind", "v_wind", "surface_pressure"}

    def test_select_variables_invalid(self):
        """Test variable selection with invalid variable."""
        variables_available = {"temp": {"model_variable": ["temperature"]}}

        # Test with invalid variable
        with pytest.raises(ValueError) as exc_info:
            _select_variables(["invalid_var"], variables_available)

        assert "Requested variable 'invalid_var' is not available in the model" in str(
            exc_info.value
        )

    def test_update_history(self):
        """Test update_history function."""
        import xarray as xr

        # Create a simple dataset
        ds = xr.Dataset()

        # Update history
        updated_ds = update_history(ds, "Test information")

        # Check that history was added
        assert "history" in updated_ds.attrs
        assert "Test information" in updated_ds.attrs["history"]
        assert "sw-swi-srm_swi-metobs-backend::" in updated_ds.attrs["history"]


class TestModelAromeArctic:
    """Test cases for ModelAromeArctic class."""

    def test_model_arome_arctic_initialization(self):
        """Test ModelAromeArctic initialization."""
        from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic

        # Test basic initialization
        model = ModelAromeArctic(longitude=-25.0, latitude=78.0, time=datetime.now())

        assert model.longitude == -25.0
        assert model.latitude == 78.0
        assert model.time is not None
        assert model.x is not None
        assert model.y is not None

        # Test class attributes
        assert model.name == "Arome Arctic"
        assert model.provider == "Norwegian Meteorological Institute"
        assert model.resolution == 2500
        assert "grid_mapping_name" in model.projection
        assert len(model.variables_surface) > 0
        assert len(model.variables_profile) > 0

    def test_profile_pressure_is_converted_from_pa_to_hpa(self):
        """The pressure profile variable returns the level pressure in hPa."""
        import xarray as xr
        from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic

        model = ModelAromeArctic(longitude=15.6, latitude=78.2, time=datetime.now())
        ds = xr.Dataset(
            {
                "air_pressure_ml": (
                    ("hybrid",),
                    np.array([30000.0, 85000.0, 101000.0]),
                    {"units": "Pa"},
                )
            }
        )

        result = model._compute_variable_functions(ds, ["pressure"])

        assert result["pressure"].values.tolist() == pytest.approx(
            [300.0, 850.0, 1010.0]
        )

    def test_profile_cloud_water_adds_liquid_and_ice_in_g_per_kg(self):
        import xarray as xr
        from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic

        model = ModelAromeArctic(longitude=15.6, latitude=78.2, time=datetime.now())
        ds = xr.Dataset(
            {
                "mass_fraction_of_cloud_condensed_water_in_air_ml": (
                    ("hybrid",),
                    np.array([0.0, 0.0002]),
                    {"units": "kg/kg"},
                ),
                "mass_fraction_of_cloud_ice_in_air_ml": (
                    ("hybrid",),
                    np.array([0.0001, 0.0003]),
                    {"units": "kg/kg"},
                ),
            }
        )

        result = model._compute_variable_functions(ds, ["cloud_water"])

        assert result["cloud_water"].values.tolist() == pytest.approx([0.1, 0.5])

    def test_profile_passthrough_variables_keep_their_units(self):
        import xarray as xr
        from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic

        model = ModelAromeArctic(longitude=15.6, latitude=78.2, time=datetime.now())
        ds = xr.Dataset(
            {
                "cloud_area_fraction_ml": (
                    ("hybrid",),
                    np.array([0.0, 0.85]),
                    {"units": "%"},
                ),
                "upward_air_velocity_ml": (
                    ("hybrid",),
                    np.array([-0.2, 0.4]),
                    {"units": "m/s"},
                ),
                "turbulent_kinetic_energy_ml": (
                    ("hybrid",),
                    np.array([0.1, 1.5]),
                    {"units": "m^2/s^2"},
                ),
            }
        )

        result = model._compute_variable_functions(
            ds, ["cloud_fraction", "vertical_velocity", "turbulent_kinetic_energy"]
        )

        assert result["cloud_fraction"].values.tolist() == pytest.approx([0.0, 85.0])
        assert result["vertical_velocity"].values.tolist() == pytest.approx([-0.2, 0.4])
        assert result["turbulent_kinetic_energy"].values.tolist() == pytest.approx(
            [0.1, 1.5]
        )

    def test_hybrid_levels_are_projected_to_height_with_the_hypsometric_equation(self):
        """In an isothermal atmosphere z = R*T/g * ln(p_surface / p)."""
        import xarray as xr
        from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic

        model = ModelAromeArctic(longitude=15.6, latitude=78.2, time=datetime.now())
        temperature = 270.0
        pressure = np.array(
            [50000.0, 80000.0, 99000.0]
        )  # top level first, as the model
        ds = xr.Dataset(
            {
                "air_pressure_ml": (("hybrid",), pressure),
                "air_temperature_ml": (("hybrid",), np.full(3, temperature)),
                "air_temperature_0m": ((), temperature),
                "surface_air_pressure": ((), 100000.0),
            }
        )

        z = model._project_hybrid_pressure_levels(ds)["z"].values

        scale_height = 287.0 * temperature / 9.81
        assert z.tolist() == pytest.approx(
            (scale_height * np.log(100000.0 / pressure)).tolist(), rel=1e-9
        )
        assert z[0] > z[1] > z[2] > 0

    def test_hybrid_projection_requires_the_level_pressure(self):
        import xarray as xr
        from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic

        model = ModelAromeArctic(longitude=15.6, latitude=78.2, time=datetime.now())

        with pytest.raises(ValueError, match="air_pressure_ml"):
            model._project_hybrid_pressure_levels(xr.Dataset())

    def test_model_arome_arctic_xy_conversion(self):
        """Test latitude/longitude to x/y conversion."""
        from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic

        # Test coordinate conversion
        model = ModelAromeArctic(longitude=-25.0, latitude=78.0, time=datetime.now())

        # The x and y should be calculated based on the projection
        assert isinstance(model.x, float)
        assert isinstance(model.y, float)

        # For the Arome Arctic projection, these should be reasonable values
        # around the projection origin
        assert abs(model.x) < 1e6
        assert abs(model.y) < 1e6

    def test_model_arome_arctic_variables_structure(self):
        """Test that ModelAromeArctic has expected variable structure."""
        from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic

        # Test surface variables
        assert "air_temperature_2m" in ModelAromeArctic.variables_surface
        assert "wind_speed_10m" in ModelAromeArctic.variables_surface
        assert "wind_direction_10m" in ModelAromeArctic.variables_surface
        assert "surface_pressure" in ModelAromeArctic.variables_surface

        # Test profile variables
        assert "air_temperature" in ModelAromeArctic.variables_profile
        assert "wind_speed" in ModelAromeArctic.variables_profile
        assert "wind_direction" in ModelAromeArctic.variables_profile
        assert "dew_point_temperature" in ModelAromeArctic.variables_profile
        assert "relative_humidity" in ModelAromeArctic.variables_profile
        assert "specific_humidity" in ModelAromeArctic.variables_profile
        assert "pressure" in ModelAromeArctic.variables_profile
        assert "cloud_fraction" in ModelAromeArctic.variables_profile
        assert "cloud_water" in ModelAromeArctic.variables_profile
        assert "vertical_velocity" in ModelAromeArctic.variables_profile
        assert "turbulent_kinetic_energy" in ModelAromeArctic.variables_profile

        # Test that each variable has required fields
        for var_name, var_info in ModelAromeArctic.variables_surface.items():
            assert "unit" in var_info
            assert "description" in var_info
            assert "model_variable" in var_info
            assert "function" in var_info

        for var_name, var_info in ModelAromeArctic.variables_profile.items():
            assert "unit" in var_info
            assert "description" in var_info
            assert "model_variable" in var_info
            assert "function" in var_info
