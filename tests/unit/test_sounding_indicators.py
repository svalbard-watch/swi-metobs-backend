import numpy as np
import pytest

from app.api.v3.endpoints.forecast_model.sounding_indicators import (
    freezing_levels,
    inversions,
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

        assert [(l.base, l.top) for l in layers] == [(0.0, 100.0), (300.0, 400.0)]
