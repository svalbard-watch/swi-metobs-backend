import numpy as np
import pytest

from app.models.sounding import ParcelLevels

from app.api.v3.endpoints.forecast_model.sounding_indicators import (
    cloud_layers,
    freezing_levels,
    icing_layers,
    inversions,
    parcel_levels,
    wind_shear_layers,
)


class TestFreezingLevels:
    def test_interpolates_the_zero_crossing(self):
        z = np.array([0.0, 1000.0, 2000.0])
        t = np.array([4.0, 1.0, -3.0])

        assert freezing_levels(z, t) == pytest.approx([1250.0])

    def test_no_crossing_when_all_below_or_all_above_zero(self):
        z = np.array([0.0, 500.0, 1000.0])

        assert freezing_levels(z, np.array([-5.0, -8.0, -12.0])) == []
        assert freezing_levels(z, np.array([5.0, 3.0, 1.0])) == []

    def test_returns_every_crossing_lowest_first(self):
        # Warm layer aloft: cold ground, thaw above, freezing again higher up.
        z = np.array([0.0, 1000.0, 2000.0, 3000.0])
        t = np.array([-2.0, 2.0, 2.0, -2.0])

        assert freezing_levels(z, t) == pytest.approx([500.0, 2500.0])

    def test_a_level_at_exactly_zero_counts_once(self):
        z = np.array([0.0, 1000.0, 2000.0])
        t = np.array([2.0, 0.0, -2.0])

        assert freezing_levels(z, t) == pytest.approx([1000.0])

    def test_ignores_missing_values(self):
        z = np.array([0.0, 1000.0, 2000.0])
        t = np.array([2.0, np.nan, -2.0])

        assert freezing_levels(z, t) == []


class TestInversions:
    def test_surface_inversion(self):
        z = np.array([10.0, 100.0, 300.0, 1000.0])
        t = np.array([-15.0, -10.0, -8.0, -12.0])

        [layer] = inversions(z, t)

        assert layer.base == 10.0
        assert layer.top == 300.0
        assert layer.strength == pytest.approx(7.0)
        assert layer.surface_based is True

    def test_elevated_inversion(self):
        z = np.array([10.0, 500.0, 900.0, 1500.0, 2500.0])
        t = np.array([-5.0, -9.0, -6.0, -4.0, -12.0])

        [layer] = inversions(z, t)

        assert (layer.base, layer.top) == (500.0, 1500.0)
        assert layer.strength == pytest.approx(5.0)
        assert layer.surface_based is False

    def test_inversion_reaching_the_top_of_the_profile_is_closed(self):
        z = np.array([10.0, 1000.0, 2000.0])
        t = np.array([-10.0, -12.0, -5.0])

        [layer] = inversions(z, t)

        assert (layer.base, layer.top) == (1000.0, 2000.0)

    def test_weak_rise_is_not_an_inversion(self):
        z = np.array([10.0, 100.0, 200.0])
        t = np.array([-5.0, -5.0, -4.8])

        assert inversions(z, t) == []

    def test_normal_lapse_rate_has_no_inversion(self):
        z = np.array([10.0, 1000.0, 2000.0])
        t = np.array([2.0, -4.0, -10.0])

        assert inversions(z, t) == []

    def test_several_layers_are_listed_from_the_ground_up(self):
        z = np.array([0.0, 100.0, 200.0, 300.0, 400.0, 500.0])
        t = np.array([-6.0, -3.0, -4.0, -6.0, -2.0, -3.0])

        layers = inversions(z, t)

        assert [(layer.base, layer.top) for layer in layers] == [
            (0.0, 100.0),
            (300.0, 400.0),
        ]


class TestCloudLayers:
    Z = np.array([10.0, 100.0, 300.0, 600.0, 1000.0, 2000.0])

    def test_edges_are_halfway_to_the_clear_levels(self):
        fraction = np.array([0.0, 0.0, 80.0, 100.0, 0.0, 0.0])

        [layer] = cloud_layers(self.Z, fraction)

        assert layer.base == pytest.approx(200.0)  # between 100 and 300
        assert layer.top == pytest.approx(800.0)  # between 600 and 1000
        assert layer.max_fraction == 100.0
        assert layer.surface_based is False

    def test_fog_starts_at_the_lowest_level(self):
        fraction = np.array([90.0, 70.0, 0.0, 0.0, 0.0, 0.0])

        [layer] = cloud_layers(self.Z, fraction)

        assert layer.base == 10.0
        assert layer.top == pytest.approx(200.0)
        assert layer.surface_based is True

    def test_cloud_reaching_the_top_of_the_profile_ends_there(self):
        fraction = np.array([0.0, 0.0, 0.0, 0.0, 60.0, 60.0])

        [layer] = cloud_layers(self.Z, fraction)

        assert layer.top == 2000.0

    def test_clear_sky_and_thin_cover_give_no_layer(self):
        assert cloud_layers(self.Z, np.zeros(6)) == []
        assert cloud_layers(self.Z, np.full(6, 49.0)) == []

    def test_separate_layers_are_kept_apart(self):
        fraction = np.array([0.0, 100.0, 0.0, 0.0, 100.0, 0.0])

        layers = cloud_layers(self.Z, fraction)

        assert len(layers) == 2
        assert layers[0].top < layers[1].base

    def test_missing_cover_counts_as_clear(self):
        fraction = np.array([np.nan, 100.0, np.nan, 0.0, 0.0, 0.0])

        assert len(cloud_layers(self.Z, fraction)) == 1


class TestParcelLevels:
    # Surface air at 20 degC with a 10 degC dew point; temperature falls 6.5 degC/km and
    # the dew point 2 degC/km, pressure follows an isothermal scale height of 8 km.
    Z = np.array([0.0, 500.0, 1000.0, 1500.0, 2000.0, 3000.0, 4000.0, 6000.0])
    P = 1000.0 * np.exp(-Z / 8000.0)
    T = 20.0 - 6.5 * Z / 1000.0
    TD = 10.0 - 2.0 * Z / 1000.0

    def test_lcl_follows_the_125_metres_per_degree_rule_of_thumb(self):
        result = parcel_levels(self.Z, self.P, self.T, self.TD)

        assert result.lcl == pytest.approx(125 * (20 - 10), abs=100)

    def test_ccl_is_above_the_lcl_and_needs_a_hotter_ground(self):
        result = parcel_levels(self.Z, self.P, self.T, self.TD)

        assert result.ccl is not None and result.lcl is not None
        assert result.ccl > result.lcl
        assert result.convective_temperature > self.T[0]

    def test_saturated_ground_puts_the_lcl_at_the_ground(self):
        result = parcel_levels(self.Z, self.P, self.T, self.T)

        assert result.lcl == pytest.approx(self.Z[0], abs=1.0)

    def test_missing_ground_values_give_no_levels(self):
        t = self.T.copy()
        t[0] = np.nan

        assert parcel_levels(self.Z, self.P, t, self.TD) == ParcelLevels()


class TestIcingLayers:
    Z = np.array([10.0, 500.0, 1000.0, 1500.0, 2500.0, 4000.0])

    def test_only_cloud_in_the_supercooled_range_counts(self):
        #               warm   cold    cold   cold    too cold
        t = np.array([5.0, 1.0, -4.0, -10.0, -25.0, -40.0])
        cloud = np.array([100.0, 100.0, 100.0, 100.0, 100.0, 0.0])

        [layer] = icing_layers(self.Z, t, cloud)

        assert layer.base == pytest.approx(
            750.0
        )  # halfway between 500 (1 degC) and 1000
        assert layer.top == pytest.approx(
            2000.0
        )  # halfway between 1500 and 2500 (-25 degC)

    def test_clear_air_does_not_ice(self):
        t = np.full(6, -8.0)

        assert icing_layers(self.Z, t, np.zeros(6)) == []


class TestWindShearLayers:
    Z = np.array([10.0, 500.0, 1000.0, 1500.0])

    def test_speed_change_over_a_layer(self):
        # 5 -> 15 m/s over the layer from 500 to 1000 m: 20 m/s per km.
        speed = np.array([5.0, 5.0, 15.0, 15.0])
        direction = np.full(4, 270.0)

        [layer] = wind_shear_layers(self.Z, speed, direction)

        assert (layer.base, layer.top) == (500.0, 1000.0)
        assert layer.shear == pytest.approx(20.0)

    def test_a_turn_of_the_wind_is_shear_even_at_constant_speed(self):
        # West to east wind at 10 m/s over 500 m: the vector changes by 20 m/s, 40 m/s per km.
        speed = np.full(4, 10.0)
        direction = np.array([270.0, 270.0, 90.0, 90.0])

        [layer] = wind_shear_layers(self.Z, speed, direction)

        assert layer.shear == pytest.approx(40.0)

    def test_steady_wind_has_no_shear(self):
        assert wind_shear_layers(self.Z, np.full(4, 8.0), np.full(4, 200.0)) == []

    def test_gentle_change_is_below_the_threshold(self):
        speed = np.array([5.0, 6.0, 7.0, 8.0])

        assert wind_shear_layers(self.Z, speed, np.full(4, 270.0)) == []
