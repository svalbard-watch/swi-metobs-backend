"""
Point-forecast endpoints with the AROME-Arctic reads replaced by small datasets:
success bodies, the NetCDF download, and every error mapping. No THREDDS access.
"""

from datetime import datetime

import numpy as np
import pytest
import xarray as xr
from fastapi.testclient import TestClient

from app.api.v3.endpoints.forecast_model.model_aa import ModelAromeArctic
from app.main import app
from app.utils.thredds_guard import ThreddsBusy, ThreddsTimeout
from tests.unit.test_sounding import frame

TIME = datetime(2026, 12, 6, 12, 0, 0)
BASE = "/v3/point-forecast/aa"


def surface_point(time=TIME):
    """What get_surface returns: one grid point at one time."""
    return xr.Dataset(
        {"air_temperature_2m": ((), -7.1234), "wind_speed_10m": ((), 4.5)},
        coords={"time": np.datetime64(time), "latitude": 78.2232, "longitude": 15.6267},
    )


def profile_point():
    """What get_profile returns: one grid point, levels along hybrid."""
    return xr.Dataset(
        {"air_temperature": (("hybrid",), [-20.0, -10.0, -5.0])},
        coords={
            "time": np.datetime64(TIME),
            "z": (("hybrid",), [3000.0, 1000.0, 10.0]),
            "hybrid": [0.5, 0.8, 1.0],
            "latitude": 78.2232,
            "longitude": 15.6267,
        },
    )


@pytest.fixture
def client():
    return TestClient(app)


def _patch(monkeypatch, method, result):
    """Replace a ModelAromeArctic read; `result` is returned, or raised if an exception."""

    def read(self, *args, **kwargs):
        if isinstance(result, BaseException):
            raise result
        return result

    monkeypatch.setattr(ModelAromeArctic, method, read)


def _query(**overrides):
    params = {"variables": ["air_temperature_2m"], "lat": 78.22, "lon": 15.63}
    params["time"] = "2026-12-06T12:00:00"
    params.update(overrides)
    return params


# --- /{model}/{ftype} ---------------------------------------------------------------


def test_surface_point(client, monkeypatch):
    _patch(monkeypatch, "get_surface", surface_point())
    r = client.get(f"{BASE}/surface", params=_query())
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "forecast_aa_surface_782232_156267"
    assert body["timeseries"] == [
        {
            "timestamp": "2026-12-06T12:00:00",
            "location": {"lat": 78.2232, "lon": 15.6267},
            "air_temperature_2m": -7.123,
            "wind_speed_10m": 4.5,
        }
    ]


def test_profile_point_has_one_entry_per_level(client, monkeypatch):
    _patch(monkeypatch, "get_profile", profile_point())
    r = client.get(f"{BASE}/profile", params=_query(variables=["air_temperature"]))
    assert r.status_code == 200
    assert [p["air_temperature"] for p in r.json()["timeseries"]] == [
        -20.0,
        -10.0,
        -5.0,
    ]


def test_time_far_from_the_forecast_is_404(client, monkeypatch):
    _patch(monkeypatch, "get_surface", surface_point(datetime(2026, 12, 6, 14)))
    r = client.get(f"{BASE}/surface", params=_query())
    assert r.status_code == 404
    assert (
        r.json()["detail"]
        == "The requested time is not available in the latest forecast."
    )


def test_time_within_the_tolerance_is_served(client, monkeypatch):
    _patch(monkeypatch, "get_surface", surface_point(datetime(2026, 12, 6, 12, 59)))
    assert client.get(f"{BASE}/surface", params=_query()).status_code == 200


@pytest.mark.parametrize(
    "error, status, detail",
    [
        (ValueError("Unknown variable: snow"), 400, "Unknown variable: snow"),
        (ThreddsBusy(), 503, ThreddsBusy.public),
        (ThreddsTimeout(), 504, ThreddsTimeout.public),
        (RuntimeError("socket closed"), 500, "Error fetching forecast data"),
    ],
    ids=["bad-variable", "busy", "timeout", "unexpected"],
)
def test_read_errors_are_mapped(client, monkeypatch, error, status, detail):
    _patch(monkeypatch, "get_surface", error)
    r = client.get(f"{BASE}/surface", params=_query())
    assert r.status_code == status
    assert r.json()["detail"].startswith(detail)
    assert "socket" not in r.json()["detail"]  # internals are not leaked


# --- /{model}/{ftype}/nc ------------------------------------------------------------


def test_netcdf_download(client, monkeypatch, tmp_path):
    _patch(monkeypatch, "get_surface", surface_point())
    r = client.get(f"{BASE}/surface/nc", params=_query())
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/x-netcdf"
    assert r.headers["content-disposition"] == (
        "attachment; filename=forecast_aa_surface_782232_156267_2026-12-06T12:00:00.nc"
    )
    path = tmp_path / "point.nc"
    path.write_bytes(r.content)
    with xr.open_dataset(path) as ds:
        assert float(ds["air_temperature_2m"]) == pytest.approx(-7.1234)


def test_netcdf_unknown_type_is_400(client):
    assert client.get(f"{BASE}/wind/nc", params=_query()).status_code == 400


# --- variables / time series / sounding edge cases ----------------------------------


def test_variables_of_an_unknown_model_is_404(client):
    assert client.get("/v3/point-forecast/nope/variables/").status_code == 404


def test_series_naive_times_are_taken_as_utc(client, monkeypatch):
    seen = {}

    def series(self, variable, start, end):
        seen.update(start=start, end=end)
        return surface_point().expand_dims("time")

    monkeypatch.setattr(ModelAromeArctic, "get_surface_series", series)
    r = client.get(
        f"{BASE}/surface/timeseries",
        params={
            "variables": ["air_temperature_2m"],
            "lat": 78.22,
            "lon": 15.63,
            "start": "2026-12-06T12:00:00",
            "end": "2026-12-06T13:00:00",
        },
    )
    assert r.status_code == 200
    assert seen == {"start": TIME, "end": datetime(2026, 12, 6, 13)}


@pytest.mark.parametrize(
    "error, status", [(ThreddsTimeout(), 504), (RuntimeError("x"), 500)]
)
def test_series_read_errors_are_mapped(client, monkeypatch, error, status):
    _patch(monkeypatch, "get_surface_series", error)
    r = client.get(
        f"{BASE}/surface/timeseries",
        params={
            "variables": ["air_temperature_2m"],
            "lat": 78.22,
            "lon": 15.63,
            "start": "2026-12-06T12:00:00Z",
            "end": "2026-12-06T13:00:00Z",
        },
    )
    assert r.status_code == status


SOUNDING = {"lat": 78.2, "lon": 15.6, "time": "2026-12-06T12:00:00Z"}


@pytest.mark.parametrize(
    "error, status", [(ValueError("outside the grid"), 400), (RuntimeError("x"), 500)]
)
def test_sounding_read_errors_are_mapped(client, monkeypatch, error, status):
    _patch(monkeypatch, "get_sounding", error)
    assert client.get(f"{BASE}/sounding", params=SOUNDING).status_code == status


def test_sounding_is_served_when_the_prefetch_cannot_start(client, monkeypatch):
    _patch(monkeypatch, "get_sounding", frame())
    _patch(monkeypatch, "prefetch_sounding", RuntimeError("no thread"))
    r = client.get(f"{BASE}/sounding", params=SOUNDING)
    assert r.status_code == 200
    assert len(r.json()["levels"]) == 6
