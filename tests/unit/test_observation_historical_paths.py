"""
Historical observation endpoints against parquet day-files in tmp_path.

LONG_TIMESERIES_PATH and STATIONS_STATUS_PATH are pointed at tmp_path, so each
test builds exactly the station tree it needs.
"""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.v3.endpoints import observation_historical as hist
from app.main import app

STATION = "ST1"


@pytest.fixture
def tree(tmp_path, monkeypatch):
    long_ts = tmp_path / "long"
    long_ts.mkdir()
    status = tmp_path / "all_dict.json"
    status.write_text(json.dumps({STATION: {"id": STATION}, "EMPTY": {"id": "EMPTY"}}))
    monkeypatch.setattr(hist, "LONG_TIMESERIES_PATH", long_ts)
    monkeypatch.setattr(hist, "STATIONS_STATUS_PATH", status)
    return long_ts


@pytest.fixture
def client():
    return TestClient(app)


def _day(tree, day, freq="10min", station=STATION, **columns):
    """Write one day-file; columns default to a temperature ramp."""
    index = pd.date_range(
        day, periods=int(pd.Timedelta("1D") / pd.Timedelta(freq)), freq=freq
    )
    data = columns or {"airTemperature": np.arange(len(index), dtype=float)}
    data = {k: (v if not np.isscalar(v) else [v] * len(index)) for k, v in data.items()}
    folder = tree / station
    folder.mkdir(exist_ok=True)
    pd.DataFrame(data, index=pd.DatetimeIndex(index, name="timestamp")).to_parquet(
        folder / f"{day}.parquet"
    )


# --- helpers ------------------------------------------------------------------------


def test_available_dates_are_sorted_and_only_parquet(tree):
    _day(tree, "2025-01-02")
    _day(tree, "2025-01-01")
    (tree / STATION / "notes.txt").write_text("x")
    assert hist.get_available_dates_for_station(STATION) == ["2025-01-01", "2025-01-02"]


def test_available_dates_unknown_station_is_404(tree):
    with pytest.raises(HTTPException) as error:
        hist.get_available_dates_for_station("NOPE")
    assert error.value.status_code == 404


def test_station_exists(tree, monkeypatch, tmp_path):
    assert hist.check_station_exists(STATION) is True
    assert hist.check_station_exists("NOPE") is False
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    monkeypatch.setattr(hist, "STATIONS_STATUS_PATH", broken)
    assert hist.check_station_exists(STATION) is False
    monkeypatch.setattr(hist, "STATIONS_STATUS_PATH", tmp_path / "missing.json")
    assert hist.check_station_exists(STATION) is False


# --- /historical/available ----------------------------------------------------------


def test_available_lists_station_directories(tree, client):
    _day(tree, "2025-01-01")
    (tree / "stray.parquet").write_text("x")  # a file at the top level is not a station
    r = client.get("/v3/historical/available")
    assert r.status_code == 200
    assert r.json() == [STATION]


def test_available_without_stations_is_404(tree, client):
    r = client.get("/v3/historical/available")
    assert r.status_code == 404
    assert r.json()["detail"] == "No stations with long timeseries data found"


def test_available_without_directory_is_404(tree, client, monkeypatch, tmp_path):
    monkeypatch.setattr(hist, "LONG_TIMESERIES_PATH", tmp_path / "gone")
    r = client.get("/v3/historical/available")
    assert r.status_code == 404
    assert r.json()["detail"] == "Long timeseries data directory not found"


# --- /historical/{id}/variables -----------------------------------------------------


def test_variables_come_from_the_first_day_file(tree, client):
    _day(tree, "2025-01-02", windSpeed=1.0)
    _day(tree, "2025-01-01", airTemperature=1.0, relativeHumidity=80.0)
    r = client.get(f"/v3/historical/{STATION}/variables")
    assert r.status_code == 200
    assert r.json() == ["airTemperature", "relativeHumidity"]


def test_variables_invalid_station_id_is_400(tree, client):
    assert client.get("/v3/historical/a.b/variables").status_code == 400


def test_variables_read_error_is_500(tree, client):
    (tree / STATION).mkdir()
    (tree / STATION / "2025-01-01.parquet").write_text("not parquet")
    r = client.get(f"/v3/historical/{STATION}/variables")
    assert r.status_code == 500
    assert r.json()["detail"] == "Error getting available variables"


@pytest.mark.parametrize("station", ["NOPE", "EMPTY"], ids=["unknown", "no-files"])
def test_variables_missing_station_or_data_is_404(tree, client, station):
    (tree / "EMPTY").mkdir()
    assert client.get(f"/v3/historical/{station}/variables").status_code == 404


# --- /historical/{id}/date-range ----------------------------------------------------


def test_date_range(tree, client):
    for day in ("2025-01-03", "2025-01-01", "2025-01-02"):
        _day(tree, day)
    r = client.get(f"/v3/historical/{STATION}/date-range")
    assert r.status_code == 200
    assert r.json() == {
        "id": STATION,
        "min_date": "2025-01-01",
        "max_date": "2025-01-03",
        "available_dates": ["2025-01-01", "2025-01-02", "2025-01-03"],
    }


@pytest.mark.parametrize(
    "station, detail",
    [
        ("NOPE", "Station not found"),  # not in the status file
        ("EMPTY", "No timeseries data available for this station"),
    ],
)
def test_date_range_404(tree, client, station, detail):
    (tree / "EMPTY").mkdir()
    r = client.get(f"/v3/historical/{station}/date-range")
    assert r.status_code == 404
    assert r.json()["detail"] == detail


def test_date_range_unexpected_error_is_500(tree, client, monkeypatch):
    def boom(_station):
        raise PermissionError("denied")

    monkeypatch.setattr(hist, "get_available_dates_for_station", boom)
    r = client.get(f"/v3/historical/{STATION}/date-range")
    assert r.status_code == 500


def test_date_range_invalid_station_id_is_400(tree, client):
    assert client.get("/v3/historical/a.b/date-range").status_code == 400


# --- /historical/{id} ---------------------------------------------------------------


def _get(client, start, end, **params):
    return client.get(
        f"/v3/historical/{STATION}",
        params={"start_date": start, "end_date": end, **params},
    )


def test_timeseries_selected_variables_keep_the_position(tree, client):
    _day(
        tree,
        "2025-01-01",
        freq="1h",
        airTemperature=-5.0,
        windSpeed=3.0,
        latitude=78.2,
        longitude=15.6,
    )
    r = _get(
        client, "2025-01-01", "2025-01-01", variables=["airTemperature", "unknown"]
    )
    assert r.status_code == 200
    points = r.json()["timeseries"]
    assert len(points) == 24
    assert points[0] == {
        "timestamp": "2025-01-01T00:00:00",
        "airTemperature": -5.0,
        "location": {"lat": 78.2, "lon": 15.6},
    }


def test_timeseries_all_variables_without_position(tree, client):
    _day(tree, "2025-01-01", freq="6h", airTemperature=1.0, windSpeed=2.0)
    _day(tree, "2025-01-02", freq="6h", airTemperature=3.0, windSpeed=4.0)
    r = _get(client, "2025-01-01", "2025-01-01")
    points = r.json()["timeseries"]
    assert [p["timestamp"][-8:] for p in points] == [
        "00:00:00",
        "06:00:00",
        "12:00:00",
        "18:00:00",
    ]
    assert points[0] == {
        "timestamp": "2025-01-01T00:00:00",
        "airTemperature": 1.0,
        "windSpeed": 2.0,
    }


def test_timeseries_too_many_timesteps_needs_resample(tree, client):
    _day(tree, "2025-01-01")  # 144 x 10 min
    _day(tree, "2025-01-02")
    r = _get(client, "2025-01-01", "2025-01-02")
    assert r.status_code == 400
    assert "exceeds maximum allowed timesteps (200)" in r.json()["detail"]


@pytest.mark.parametrize(
    "freq, days",
    [("10min", ["2025-01-01", "2025-01-02", "2025-01-03"]), ("1min", ["2025-01-01"])],
    ids=["10-min-3-days", "1-min-1-day"],
)
def test_timeseries_resample_fits_the_limit(tree, client, freq, days):
    for day in days:
        _day(tree, day, freq=freq)
    r = _get(client, days[0], days[-1], resample="true")
    assert r.status_code == 200
    stamps = pd.to_datetime([p["timestamp"] for p in r.json()["timeseries"]])
    assert 0 < len(stamps) <= hist.MAX_TIMESTEPS
    step = stamps[1] - stamps[0]
    assert step >= pd.Timedelta("10min") and step % pd.Timedelta(
        "10min"
    ) == pd.Timedelta(0)
    assert stamps[0] == pd.Timestamp(days[0])


def test_resample_skips_bins_without_records(tree, client):
    _day(tree, "2025-01-01")
    _day(tree, "2025-01-03")  # 2025-01-02 is missing: the station was down
    r = _get(client, "2025-01-01", "2025-01-03", resample="true")
    assert r.status_code == 200
    days = {p["timestamp"][:10] for p in r.json()["timeseries"]}
    assert days == {"2025-01-01", "2025-01-03"}


@pytest.mark.parametrize(
    "span, minutes",
    [
        ("100min", 10),
        ("1990min", 10),
        ("1991min", 20),
        ("1D", 10),
        ("3D", 30),
        ("366D", 2650),
    ],
)
def test_resample_minutes(span, minutes):
    index = pd.DatetimeIndex(
        [pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-01") + pd.Timedelta(span)]
    )
    assert hist.resample_minutes(index) == minutes
    bins = pd.Timedelta(span) // pd.Timedelta(minutes=minutes) + 1
    assert minutes == 10 or bins <= hist.MAX_TIMESTEPS


@pytest.mark.parametrize(
    "station, start, end, detail",
    [
        ("NOPE", "2025-01-01", "2025-01-01", "Station NOPE not found"),
        (
            "EMPTY",
            "2025-01-01",
            "2025-01-01",
            "Historical data not available for station EMPTY",
        ),
        (
            STATION,
            "2024-01-01",
            "2024-01-31",
            "No historical data available for the station ST1",
        ),
    ],
)
def test_timeseries_404(tree, client, station, start, end, detail):
    _day(tree, "2025-01-01")
    (tree / "EMPTY").mkdir()
    r = client.get(
        f"/v3/historical/{station}", params={"start_date": start, "end_date": end}
    )
    assert r.status_code == 404
    assert r.json()["detail"].startswith(detail)


def test_timeseries_read_error_is_500(tree, client):
    (tree / STATION).mkdir()
    (tree / STATION / "2025-01-01.parquet").write_text("not parquet")
    r = _get(client, "2025-01-01", "2025-01-01")
    assert r.status_code == 500
    assert r.json()["detail"] == "Server error loading timeseries data range"


@pytest.mark.parametrize(
    "params",
    [
        {"start_date": "01-01-2025", "end_date": "2025-01-02"},
        {"start_date": "2025-01-01", "end_date": "2025-01-02", "variables": "a b"},
    ],
)
def test_timeseries_invalid_request_is_400(tree, client, params):
    assert client.get(f"/v3/historical/{STATION}", params=params).status_code == 400
