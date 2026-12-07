"""GitHub fetcher: configuration parsing, the Redis/in-process counters and locks, and
the failure paths not covered by test_github_proxy.py. No network."""

import asyncio
import time

import pytest

from app.utils import cache as cache_module
from app.utils import github_proxy as gp
from app.utils.cache import MemoryCache
from tests.unit.fake_redis import FakeRedis
from tests.unit.test_github_proxy import FakeClient, FakeResponse


class Broken:
    """A cache backend whose every call fails, like Redis going away."""

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise ConnectionError("redis down")

        return fail


@pytest.fixture
def backend(monkeypatch):
    """Use the given backend for the proxy and the shared cache."""

    def use(instance):
        monkeypatch.setattr(cache_module, "get_cache_backend", lambda: instance)
        monkeypatch.setattr(gp, "get_cache_backend", lambda: instance)
        return instance

    gp._local_counters.clear()
    for var in (
        "SWI_GITHUB_MAX_CALLS_PER_HOUR",
        "SWI_GITHUB_MAX_RAW_CALLS_PER_HOUR",
        "SWI_GITHUB_REFRESH_HOURS",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(gp.httpx, "AsyncClient", FakeClient)
    FakeClient.responses, FakeClient.calls = [], []
    yield use
    gp._local_counters.clear()


# --- configuration ------------------------------------------------------------------


def test_budgets_default_and_ignore_garbage(backend, monkeypatch):
    assert gp._budget(gp.API_HOST) == 20
    assert gp._budget("raw.githubusercontent.com") == 120
    monkeypatch.setenv("SWI_GITHUB_MAX_CALLS_PER_HOUR", "lots")
    monkeypatch.setenv("SWI_GITHUB_MAX_RAW_CALLS_PER_HOUR", "5")
    assert gp._budget(gp.API_HOST) == 20
    assert gp._budget("raw.githubusercontent.com") == 5


@pytest.mark.parametrize(
    "value, seconds",
    [(None, 6 * 3600), ("1.5", 5400), ("often", 6 * 3600), ("0", gp.MIN_BACKOFF)],
)
def test_refresh_interval(backend, monkeypatch, value, seconds):
    if value is not None:
        monkeypatch.setenv("SWI_GITHUB_REFRESH_HOURS", value)
    assert gp.refresh_interval() == seconds


# --- counters -----------------------------------------------------------------------


def test_redis_counter_is_atomic_and_expires(backend):
    redis = backend(FakeRedis())
    assert [gp._increment("k", 100) for _ in range(3)] == [1, 2, 3]
    _, expires_at = redis._data["k"]
    assert expires_at is not None  # the TTL was set on the first increment
    assert gp._local_counters == {}


def test_memory_cache_counter(backend):
    backend(MemoryCache())
    assert [gp._increment("k", 100) for _ in range(2)] == [1, 2]
    assert gp._local_counters == {}


@pytest.mark.parametrize("instance", [None, Broken()], ids=["no-cache", "cache-down"])
def test_counter_falls_back_to_the_process(backend, instance):
    backend(instance)
    assert [gp._increment("k", 100) for _ in range(2)] == [1, 2]
    assert gp._local_counters == {"k": 2}


# --- locks --------------------------------------------------------------------------


@pytest.mark.parametrize("make", [FakeRedis, MemoryCache], ids=["redis", "memory"])
def test_lock_is_taken_once(backend, make):
    backend(make())
    assert gp.try_lock("cycle", 60) is True
    assert gp.try_lock("cycle", 60) is False
    assert gp.try_lock("other", 60) is True


@pytest.mark.parametrize("instance", [None, Broken()], ids=["no-cache", "cache-down"])
def test_lock_without_a_working_cache_lets_the_worker_run(backend, instance):
    backend(instance)
    assert gp.try_lock("cycle", 60) is True
    assert gp.try_lock("cycle", 60) is True


# --- backoff ------------------------------------------------------------------------


def test_unparseable_retry_after_falls_back_to_the_exponential_delay(backend):
    backend(MemoryCache())
    before = time.time()
    gp._set_backoff(FakeResponse(status=429, headers={"retry-after": "soon"}))
    until = gp._backoff_until()
    assert before + gp.MIN_BACKOFF <= until <= time.time() + gp.MIN_BACKOFF


def test_clear_backoff_resets_the_failure_count(backend):
    backend(MemoryCache())
    gp._set_backoff(None)
    gp._set_backoff(None)
    assert cache_module.shared_cache_get(gp.BACKOFF_KEY)["fails"] == 2
    gp._clear_backoff()
    assert cache_module.shared_cache_get(gp.BACKOFF_KEY) == {"until": 0, "fails": 0}


async def test_invalid_json_backs_off(backend):
    backend(MemoryCache())
    FakeClient.responses = [FakeResponse(body="<html>rate limited</html>")]
    with pytest.raises(gp.UpstreamUnavailable, match="invalid JSON"):
        await gp.fetch(
            "releases", "https://api.github.com/repos/o/r/releases", as_json=True
        )
    assert gp._backoff_until() > time.time()
    assert gp.get_entry("releases") is None


async def test_refresh_loop_survives_a_crashing_cycle(backend, monkeypatch):
    backend(MemoryCache())
    cycles = []

    async def crash(refreshers, force):
        cycles.append(force)
        raise RuntimeError("cache exploded")

    async def sleep(_seconds):
        if len(cycles) == 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(gp, "run_cycle", crash)
    monkeypatch.setattr(gp.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        await gp.refresh_loop([])
    assert cycles == [True, False]  # forced at start-up only
