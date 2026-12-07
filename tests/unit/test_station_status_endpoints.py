"""
/station-status endpoints against status files in tmp_path, plus the StationPosition
helpers that check lat/lon come in pairs.
"""

import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.api.v3.endpoints import stations_informations as si
from app.main import app
from app.models.stations import StationDataRequestModel, StationPosition


def _station(sid, name):
    return {
        "id": sid,
        "name": name,
        "type": "fixed",
        "location": {"lat": 78.2, "lon": 15.6},
        "variables": ["airTemperature"],
        "status": "online",
        "last_updated": datetime(2025, 1, 1).isoformat(),
        "project": "test",
        "icon": "icon.svg",
    }


STATIONS = {
    "SN99840": _station("SN99840", "Svalbard Lufthavn"),
    "SN99910": _station("SN99910", "Ny-Ålesund"),
    "SN99880": _station("SN99880", "Pyramiden"),
}


@pytest.fixture
def files(tmp_path, monkeypatch):
    paths = {
        "STATIONS_FILE": tmp_path / "all.json",
        "ONLINE_STATIONS_FILE": tmp_path / "online.json",
        "OFFLINE_STATIONS_FILE": tmp_path / "offline.json",
    }
    for attr, path in paths.items():
        monkeypatch.setattr(si, attr, path)
    return paths


@pytest.fixture
def client():
    return TestClient(app)


def _write(files, content, *which):
    for name in which:
        files[name].write_text(
            content if isinstance(content, str) else json.dumps(content)
        )


LISTS = [
    ("/v3/station-status/", "STATIONS_FILE"),
    ("/v3/station-status/online", "ONLINE_STATIONS_FILE"),
    ("/v3/station-status/offline", "OFFLINE_STATIONS_FILE"),
]


@pytest.mark.parametrize("url, name", LISTS)
def test_lists_return_the_status_file(files, client, url, name):
    _write(files, STATIONS, name)
    r = client.get(url)
    assert r.status_code == 200
    assert set(r.json()) == set(STATIONS)
    assert r.json()["SN99910"]["name"] == "Ny-Ålesund"


@pytest.mark.parametrize("url, name", LISTS)
def test_lists_without_file_are_503(files, client, url, name):
    assert client.get(url).status_code == 503


@pytest.mark.parametrize("url, name", LISTS)
def test_lists_with_corrupt_file_are_500(files, client, url, name):
    _write(files, "{half", name)
    assert client.get(url).status_code == 500


def test_one_station(files, client):
    _write(files, STATIONS, "STATIONS_FILE")
    r = client.get("/v3/station-status/SN99840")
    assert r.status_code == 200
    assert r.json()["name"] == "Svalbard Lufthavn"


@pytest.mark.parametrize(
    "content, sid, status",
    [
        (STATIONS, "SN00000", 404),
        (None, "SN99840", 503),
        ("{half", "SN99840", 500),
        (STATIONS, "bad.id", 400),
    ],
    ids=["unknown", "no-file", "corrupt", "invalid-id"],
)
def test_one_station_errors(files, client, content, sid, status):
    if content is not None:
        _write(files, content, "STATIONS_FILE")
    assert client.get(f"/v3/station-status/{sid}").status_code == status


def test_search_is_fuzzy_and_drops_weak_matches(files, client):
    _write(files, STATIONS, "STATIONS_FILE")
    r = client.get("/v3/station-status/search", params={"q": "lufthavn"})
    assert r.status_code == 200
    assert [s["id"] for s in r.json()["items"]] == ["SN99840"]


def test_search_limit(files, client):
    _write(files, STATIONS, "STATIONS_FILE")
    r = client.get(
        "/v3/station-status/search", params={"q": "Svalbard Lufthavn", "limit": 1}
    )
    assert [s["id"] for s in r.json()["items"]] == ["SN99840"]


@pytest.mark.parametrize(
    "content",
    [None, "{half", {"X": {"id": "X"}}],
    ids=["no-file", "corrupt", "no-name"],
)
def test_search_errors_are_500(files, client, content):
    if content is not None:
        _write(files, content, "STATIONS_FILE")
    r = client.get("/v3/station-status/search", params={"q": "x"})
    assert r.status_code == 500


# --- StationPosition / request models -----------------------------------------------


@pytest.mark.parametrize("data", [{"lat": 1.0}, {"lon": 1.0}])
def test_position_model_validate_needs_both_coordinates(data):
    with pytest.raises(ValueError, match="both be None or both be float"):
        StationPosition.model_validate(data)
    with pytest.raises(ValueError, match="both be None or both be float"):
        StationPosition.validate_both_or_none(data)


@pytest.mark.parametrize("data", [{"lat": 1.0, "lon": 2.0}, {}])
def test_position_model_validate_pairs(data):
    assert StationPosition.model_validate(data) == StationPosition(**data)
    assert StationPosition.validate_both_or_none(data) == data


def test_request_model_rejects_bad_variable_names():
    with pytest.raises(ValueError, match="Invalid variable name: 'a b'"):
        StationDataRequestModel(
            id="ST1",
            start_date="2025-01-01",
            end_date="2025-01-02",
            variables=["ok", "a b"],
        )
