from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from app.utils.cors import cors_options

ORIGIN = "https://svalbardwatch.no"


def client_for(origins: str) -> TestClient:
    app = FastAPI()
    app.add_middleware(CORSMiddleware, **cors_options(origins))

    @app.get("/thing")
    def thing():
        return {"ok": True}

    return TestClient(app)


def preflight(client: TestClient, method: str, origin: str = ORIGIN):
    return client.options(
        "/thing",
        headers={"Origin": origin, "Access-Control-Request-Method": method},
    )


def test_reads_a_comma_separated_list_and_skips_blanks():
    assert cors_options(f" {ORIGIN}, ,https://preprod.svalbardwatch.no,")[
        "allow_origins"
    ] == [ORIGIN, "https://preprod.svalbardwatch.no"]
    assert cors_options("")["allow_origins"] == []


def test_a_listed_origin_may_read_without_credentials():
    response = client_for(ORIGIN).get("/thing", headers={"Origin": ORIGIN})
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers


def test_preflight_allows_get_and_refuses_writes():
    client = client_for(ORIGIN)
    allowed = preflight(client, "GET")
    assert allowed.status_code == 200
    assert "access-control-allow-credentials" not in allowed.headers
    assert set(allowed.headers["access-control-allow-methods"].split(", ")) == {
        "GET",
        "HEAD",
        "OPTIONS",
    }
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        assert preflight(client, method).status_code == 400


def test_an_unlisted_origin_gets_no_cors_header():
    response = client_for(ORIGIN).get(
        "/thing", headers={"Origin": "https://evil.example"}
    )
    assert "access-control-allow-origin" not in response.headers
