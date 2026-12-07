"""
Forecast raster listing and velocity download against a forecast tree in tmp_path.

safe_join(..., relative=True) returns paths relative to the working directory, so
each test runs from tmp_path with BASE_DIR = ./forecast, like the service runs from
its app directory with ./data/forecast.
"""

import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.v3.endpoints import forecast_rasters as fr
from app.main import app

STAMP = "%Y-%m-%dT%H%M%SZ"


def _stamp(hours):
    when = datetime.now(timezone.utc).replace(
        tzinfo=None, minute=0, second=0, microsecond=0
    )
    return (when + timedelta(hours=hours)).strftime(STAMP)


def _touch(path: Path, content=b""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


@pytest.fixture
def forecast(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(fr, "BASE_DIR", Path("./forecast"))
    return tmp_path / "forecast"


@pytest.fixture
def client():
    return TestClient(app)


def _tree(root: Path):
    """aa: two cog variables + one velocity variable; ec: a velocity variable only."""
    _touch(root / "aa" / "cog" / f"cog_air_temperature_{_stamp(1)}.tif")
    _touch(root / "aa" / "cog" / f"cog_air_temperature_{_stamp(2)}.tif")
    _touch(root / "aa" / "cog" / f"cog_precipitation_{_stamp(1)}.tif")
    _touch(root / "aa" / "cog" / "cog_nostamp.tif")  # no timestamp part: ignored
    _touch(root / "aa" / "cog" / "readme.txt")  # not a cog: ignored
    payload = gzip.compress(json.dumps([{"header": {}, "data": [1, 2]}]).encode())
    _touch(
        root / "aa" / "velocity" / f"leaflet_velocity_wind_{_stamp(1)}.json.gz", payload
    )
    _touch(root / "aa" / "velocity" / "leaflet_velocity_wind.json.gz")  # no timestamp
    _touch(root / "aa" / "velocity" / "wind.json")  # not a velocity file
    _touch(
        root / "ec" / "velocity" / f"leaflet_velocity_wind_{_stamp(3)}.json.gz", payload
    )
    _touch(root / "not_a_model.txt")
    return payload


# --- get_available_variables --------------------------------------------------------


def test_no_forecast_directory_means_no_variables(forecast):
    assert fr.get_available_variables() == []


def test_variables_are_listed_per_model_and_type(forecast):
    _tree(forecast)
    found = sorted(
        (v["model"], v["type"], v["variable"]) for v in fr.get_available_variables()
    )
    assert found == [
        ("aa", "cog", "air_temperature"),
        ("aa", "cog", "precipitation"),
        ("aa", "velocity", "wind"),
        ("ec", "velocity", "wind"),
    ]


# --- /forecast/available/ -----------------------------------------------------------


def test_available_without_forecast_directory_is_404(forecast, client):
    r = client.get("/v3/forecast/available/")
    assert r.status_code == 404
    assert r.json()["detail"] == "Forecast not available"


def test_available_with_empty_forecast_directory_is_404(forecast, client):
    forecast.mkdir()
    r = client.get("/v3/forecast/available/")
    assert r.status_code == 404
    assert r.json()["detail"] == "No variables found in the forecast directory"


@pytest.mark.parametrize(
    "query, expected",
    [
        ("type=velocity", {("aa", "wind"), ("ec", "wind")}),
        ("model=ec", {("ec", "wind")}),
        ("type=cog&model=aa", {("aa", "air_temperature"), ("aa", "precipitation")}),
    ],
)
def test_available_filters(forecast, client, query, expected):
    _tree(forecast)
    r = client.get(f"/v3/forecast/available/?{query}")
    assert r.status_code == 200
    assert {(v["model"], v["variable"]) for v in r.json()["variables"]} == expected


def test_available_filter_without_match_is_404(forecast, client):
    _tree(forecast)
    r = client.get("/v3/forecast/available/?type=cog&model=ec")
    assert r.status_code == 404
    assert r.json()["detail"] == "No variables found matching the specified filters"


# --- /forecast/list/ ----------------------------------------------------------------


def test_list_cog_files_in_the_hour_window(forecast, client):
    _tree(forecast)
    _touch(
        forecast / "aa" / "cog" / f"cog_air_temperature_{_stamp(-48)}.tif"
    )  # too old
    _touch(forecast / "aa" / "cog" / "cog_air_temperature_yesterday.tif")  # bad stamp

    r = client.get(
        "/v3/forecast/list/?variable=air_temperature&start_hour=0&end_hour=6"
    )

    assert r.status_code == 200
    assert r.headers["Cache-Control"] == "public, max-age=600"
    files = r.json()["forecast"]
    assert sorted(f["timestamp"] for f in files) == [_stamp(1), _stamp(2)]
    assert {f["model"] for f in files} == {"aa"}
    assert all(
        f["file_path"]
        == str(
            Path("forecast")
            / "aa"
            / "cog"
            / f"cog_air_temperature_{f['timestamp']}.tif"
        )
        for f in files
    )


def test_list_velocity_files_link_to_the_download_endpoint(forecast, client):
    _tree(forecast)
    _touch(
        forecast / "ec" / "velocity" / "leaflet_velocity_wind_soon.json.gz"
    )  # bad stamp

    r = client.get(
        "/v3/forecast/list/?variable=wind&file_type=velocity&model=aa&model=ec"
    )

    assert r.status_code == 200
    files = sorted(r.json()["forecast"], key=lambda f: f["model"])
    assert [f["model"] for f in files] == ["aa", "ec"]
    assert files[0]["file_path"].endswith(
        f"/v3/forecast/files/velocity/aa/leaflet_velocity_wind_{_stamp(1)}.json.gz"
    )


def test_list_skips_models_without_that_file_type(forecast, client):
    _tree(forecast)
    r = client.get("/v3/forecast/list/?variable=wind&file_type=cog&model=ec")
    assert r.status_code == 404
    assert r.json()["detail"] == (
        "No cog files found for the given variable, model, and hour range"
    )


def test_list_without_forecast_directory_is_404(forecast, client):
    r = client.get("/v3/forecast/list/?variable=air_temperature")
    assert r.status_code == 404
    assert r.json()["detail"] == "Forecast not available"


@pytest.mark.parametrize(
    "query", ["variable=../etc", "variable=t&start_hour=-500", "variable=t&model=a%2Fb"]
)
def test_list_rejects_invalid_requests(forecast, client, query):
    r = client.get(f"/v3/forecast/list/?{query}")
    assert r.status_code == 400
    assert r.json()["detail"].startswith("Invalid request format")


# --- /forecast/files/velocity/{model}/{filename} -----------------------------------


def test_velocity_download_is_gzip_json(forecast, client):
    payload = _tree(forecast)
    name = f"leaflet_velocity_wind_{_stamp(1)}.json.gz"

    r = client.get(
        f"/v3/forecast/files/velocity/aa/{name}", headers={"Accept-Encoding": "gzip"}
    )

    assert r.status_code == 200
    assert r.headers["Content-Encoding"] == "gzip"
    assert r.headers["Content-Type"].startswith("application/json")
    assert r.headers["Cache-Control"] == "public, max-age=600"
    assert r.json() == json.loads(gzip.decompress(payload))  # httpx inflated it


def test_velocity_download_needs_gzip(forecast, client):
    _tree(forecast)
    r = client.get(
        f"/v3/forecast/files/velocity/aa/leaflet_velocity_wind_{_stamp(1)}.json.gz",
        headers={"Accept-Encoding": "identity"},
    )
    assert r.status_code == 406


def test_velocity_download_missing_file_is_404(forecast, client):
    _tree(forecast)
    r = client.get("/v3/forecast/files/velocity/aa/nope.json.gz")
    assert r.status_code == 404
    assert r.json()["detail"] == "Velocity file not found"
