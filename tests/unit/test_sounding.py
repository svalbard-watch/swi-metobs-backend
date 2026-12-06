from datetime import datetime

import numpy as np
import pytest
import xarray as xr
from fastapi.testclient import TestClient

from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic
from app.api.v3.endpoints.forecast_model.sounding import (
    SOUNDING_VARIABLES,
    build_sounding,
)
from app.main import app
from app.utils.thredds_guard import ThreddsBusy, ThreddsTimeout

TIME = datetime(2026, 12, 6, 12, 0, 0)


def frame(**overrides) -> xr.Dataset:
    """One forecast frame, model order: the top level first, the ground last."""
    levels = {
        "z": [6000.0, 3000.0, 1500.0, 800.0, 300.0, 10.0],
        "pressure": [470.0, 700.0, 850.0, 920.0, 970.0, 1000.0],
        "air_temperature": [-30.0, -15.0, -6.0, -3.0, -5.0, -8.0],
        "dew_point_temperature": [-35.0, -20.0, -7.0, -3.5, -6.0, -9.0],
        "relative_humidity": [40.0, 50.0, 90.0, 97.0, 92.0, 90.0],
        "wind_speed": [20.0, 14.0, 10.0, 8.0, 5.0, 3.0],
        "wind_direction": [250.0, 250.0, 240.0, 230.0, 200.0, 190.0],
        "cloud_fraction": [0.0, 0.0, 80.0, 100.0, 0.0, 0.0],
        "cloud_water": [0.0, 0.0, 0.1, 0.2, 0.0, 0.0],
        "vertical_velocity": [0.0, 0.0, 0.1, 0.1, 0.0, 0.0],
        "turbulent_kinetic_energy": [0.0, 0.1, 0.3, 0.4, 0.2, 0.1],
    }
    levels.update(overrides)
    return xr.Dataset(
        {name: (("hybrid",), np.array(values)) for name, values in levels.items()},
        coords={"time": np.datetime64(TIME)},
    )


class TestBuildSounding:
    def test_levels_run_from_the_ground_up(self):
        sounding = build_sounding(frame(), "forecast_aa_sounding_1_2", 78.2, 15.6)

        assert [level.z for level in sounding.levels] == [
            10.0,
            300.0,
            800.0,
            1500.0,
            3000.0,
            6000.0,
        ]
        assert sounding.levels[0].pressure == 1000.0
        assert sounding.levels[0].air_temperature == -8.0

    def test_header_carries_the_point_and_the_time(self):
        sounding = build_sounding(frame(), "forecast_aa_sounding_1_2", 78.21234, 15.6)

        assert sounding.id == "forecast_aa_sounding_1_2"
        assert sounding.timestamp == TIME
        assert (sounding.location.lat, sounding.location.lon) == (78.2123, 15.6)

    def test_indicators_are_derived_from_the_profile(self):
        indicators = build_sounding(frame(), "id", 78.2, 15.6).indicators

        assert indicators.freezing_levels == []  # below 0 degC all the way
        [inversion] = indicators.inversions
        assert (inversion.base, inversion.top, inversion.strength) == (10.0, 800.0, 5.0)
        assert inversion.surface_based is True
        assert len(indicators.cloud_layers) == 1
        assert indicators.cloud_layers[0].base == pytest.approx(
            550.0
        )  # halfway between 300 (clear) and 800
        assert indicators.parcel.lcl is not None

    def test_a_missing_value_is_left_out_of_the_level(self):
        temperature = [-30.0, -15.0, -6.0, -3.0, -5.0, np.nan]

        sounding = build_sounding(frame(air_temperature=temperature), "id", 78.2, 15.6)

        assert sounding.levels[0].air_temperature is None
        assert sounding.levels[0].pressure == 1000.0

    def test_every_sounding_variable_is_part_of_the_model_profile(self):
        assert set(SOUNDING_VARIABLES) <= set(ModelAromeArctic.variables_profile)


class TestSoundingEndpoint:
    URL = "/v3/point-forecast/aa/sounding"

    @pytest.fixture
    def client(self):
        return TestClient(app)

    @pytest.fixture
    def model(self, monkeypatch):
        calls = []

        def get_sounding(self, variable):
            calls.append(variable)
            return frame()

        monkeypatch.setattr(ModelAromeArctic, "get_sounding", get_sounding)
        monkeypatch.setattr(
            ModelAromeArctic,
            "prefetch_sounding",
            lambda self, variable: self.prefetched.append(variable),
        )
        monkeypatch.setattr(ModelAromeArctic, "prefetched", [], raising=False)
        return calls

    def query(self, **overrides):
        params = {"lat": 78.2, "lon": 15.6, "time": "2026-12-06T12:00:00Z"}
        params.update(overrides)
        return params

    def test_returns_the_levels_and_the_indicators(self, client, model):
        response = client.get(self.URL, params=self.query())

        assert response.status_code == 200
        body = response.json()
        assert len(body["levels"]) == 6
        assert set(body["indicators"]) == {
            "freezing_levels",
            "inversions",
            "cloud_layers",
            "icing_layers",
            "wind_shear_layers",
            "parcel",
        }
        assert model == [list(SOUNDING_VARIABLES)]

    def test_reads_the_other_steps_in_the_background_once_it_has_the_frame(
        self, client, model
    ):
        client.get(self.URL, params=self.query())

        assert ModelAromeArctic.prefetched == [list(SOUNDING_VARIABLES)]

    def test_does_not_prefetch_for_a_refused_time(self, client, model):
        client.get(self.URL, params=self.query(time="2026-12-09T12:00:00Z"))

        assert ModelAromeArctic.prefetched == []

    def test_is_not_mistaken_for_a_profile_type(self, client, model):
        # `/{model}/{ftype}` also matches this path and refuses unknown types.
        assert client.get(self.URL, params=self.query()).status_code != 400

    def test_refuses_a_time_far_from_the_forecast(self, client, model):
        response = client.get(self.URL, params=self.query(time="2026-12-09T12:00:00Z"))

        assert response.status_code == 404

    def test_rejects_an_unknown_model(self, client, model):
        response = client.get("/v3/point-forecast/nope/sounding", params=self.query())

        assert response.status_code == 404

    def test_rejects_an_invalid_time(self, client, model):
        assert client.get(self.URL, params=self.query(time="soon")).status_code == 400


class TestThreddsFailures:
    """A THREDDS problem answers an error, and never blocks the rest of the API."""

    URL = "/v3/point-forecast/aa/sounding"
    PARAMS = {"lat": 78.2, "lon": 15.6, "time": "2026-12-06T12:00:00Z"}

    @pytest.mark.parametrize(
        "error, status",
        [(ThreddsTimeout("slow"), 504), (ThreddsBusy("busy"), 503)],
    )
    def test_answers_503_or_504_with_a_short_message(self, monkeypatch, error, status):
        def get_sounding(self, variable):
            raise error

        monkeypatch.setattr(ModelAromeArctic, "get_sounding", get_sounding)
        response = TestClient(app).get(self.URL, params=self.PARAMS)

        assert response.status_code == status
        assert response.json()["detail"].startswith(error.public)

    async def test_health_answers_while_a_thredds_read_hangs(self, monkeypatch):
        import asyncio
        import threading

        import httpx

        started, release = threading.Event(), threading.Event()

        def get_sounding(self, variable):
            started.set()
            release.wait(10)  # a THREDDS read that does not come back
            raise ThreddsTimeout("slow")

        monkeypatch.setattr(ModelAromeArctic, "get_sounding", get_sounding)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://t"
        ) as client:
            slow = asyncio.create_task(client.get(self.URL, params=self.PARAMS))
            while not started.is_set():
                await asyncio.sleep(0.01)
            health = await asyncio.wait_for(client.get("/health"), timeout=3)
            assert health.status_code in (200, 503)  # answered, whatever its content
            assert not slow.done()
            release.set()
            assert (await slow).status_code == 504
