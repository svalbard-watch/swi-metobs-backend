"""The connector's single connection, deadlines, recovery and shared frame cache."""

import threading
import time
from datetime import datetime

import numpy as np
import pytest
import xarray as xr
from pyproj import CRS, Transformer

import app.api.v3.endpoints.forecast_model.model_aa as model_aa
import app.utils.cache as cache_module
from app.api.v3.endpoints.forecast_model.model_aa import (
    ModelAromeArctic,
    ModelAromeArcticConnector,
)
from app.utils import thredds_guard as guard
from app.utils.thredds_guard import ThreddsBusy, ThreddsTimeout
from tests.unit.fake_redis import FakeRedis

TIMES = np.datetime64("2026-12-06T00:00") + np.arange(4) * np.timedelta64(1, "h")
STEP = datetime(2026, 12, 6, 1)
VARIABLES = frozenset({"v"})


def make_dataset():
    return xr.Dataset(
        {"v": (("time", "y", "x"), np.arange(8.0).reshape(4, 1, 2))},
        coords={"time": TIMES, "x": [0.0, 2500.0], "y": [0.0]},
    )


class FakeThredds:
    """Stands in for xr.open_dataset on the THREDDS URL; counts and can hang opens."""

    def __init__(self):
        self.opens = 0
        self.closed = 0
        self.hang = threading.Event()  # set: opens block until `unhang` is set
        self.unhang = threading.Event()
        self.active = 0
        self.peak = 0
        self._mutex = threading.Lock()

    def open_dataset(self, url):
        with self._mutex:
            self.opens += 1
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            if self.hang.is_set():
                self.unhang.wait(10)
            time.sleep(0.01)
            ds = make_dataset()
            ds.set_close(lambda: setattr(self, "closed", self.closed + 1))
            return ds
        finally:
            with self._mutex:
                self.active -= 1


@pytest.fixture
def thredds(monkeypatch):
    fake = FakeThredds()
    monkeypatch.setattr(model_aa.xr, "open_dataset", fake.open_dataset)
    monkeypatch.setenv("SWI_THREDDS_TIMEOUT", "0.3")
    monkeypatch.setenv("SWI_THREDDS_OPEN_TIMEOUT", "0.3")
    monkeypatch.setenv("SWI_THREDDS_FAILURE_COOLDOWN", "0")
    monkeypatch.setattr(guard, "_local_slot", guard.LocalSlot())
    yield fake
    fake.unhang.set()


@pytest.fixture
def redis_backend(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(cache_module, "get_cache_backend", lambda: fake)
    monkeypatch.setattr(guard, "get_cache_backend", lambda: fake)
    return fake


@pytest.fixture
def no_cache(monkeypatch):
    monkeypatch.setattr(cache_module, "get_cache_backend", lambda: None)
    monkeypatch.setattr(guard, "get_cache_backend", lambda: None)


@pytest.fixture
def connector():
    conn = ModelAromeArcticConnector()
    saved = (conn.ds, conn.ds_grid, conn._times, conn._run, conn._unavailable_until)
    conn.ds = conn.ds_grid = conn._times = conn._run = None
    conn._unavailable_until = 0.0
    conn.get_subset.cache_clear()
    conn.get_subset_range.cache_clear()
    yield conn
    conn.get_subset.cache_clear()
    conn.get_subset_range.cache_clear()
    conn.ds, conn.ds_grid, conn._times, conn._run, conn._unavailable_until = saved


def forget_worker(conn):
    """What another worker of the replica looks like: nothing local, only Redis."""
    conn.ds = conn.ds_grid = conn._times = conn._run = None
    conn.get_subset.cache_clear()
    conn.get_subset_range.cache_clear()


class TestSharedFrames:
    def test_a_frame_read_by_one_worker_is_served_to_the_others(
        self, connector, thredds, redis_backend
    ):
        first = connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert thredds.opens == 1

        forget_worker(connector)
        second = connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)

        assert thredds.opens == 1  # THREDDS was not touched again
        xr.testing.assert_equal(first, second)
        assert float(second["v"]) == 2.0  # step 1, first column

    def test_time_axis_is_known_by_other_workers_without_opening(
        self, connector, thredds, redis_backend
    ):
        connector.snap_time(STEP)
        forget_worker(connector)
        assert connector.snap_time(datetime(2026, 12, 6, 1, 20)) == STEP
        assert thredds.opens == 1

    def test_ranges_are_shared_too(self, connector, thredds, redis_backend):
        args = dict(
            x=0.0,
            y=0.0,
            start=datetime(2026, 12, 6, 1),
            end=datetime(2026, 12, 6, 2),
            variables=VARIABLES,
        )
        first = connector.get_subset_range(**args)
        forget_worker(connector)
        second = connector.get_subset_range(**args)
        assert thredds.opens == 1
        assert first.sizes["time"] == second.sizes["time"] == 2

    def test_points_of_one_grid_cell_share_a_frame(self, connector):
        """The key holds the grid point, not the requested one: a click 1 km away does not
        read the upstream again."""
        to_degrees = Transformer.from_crs(
            CRS.from_proj4(ModelAromeArctic.projection["proj4"]), 4326, always_xy=True
        )
        connector._run = "run"

        def key(x, y):
            lon, lat = to_degrees.transform(x, y)
            model = ModelAromeArctic(longitude=lon, latitude=lat, time=STEP)
            return connector._frame_key("point", model.x, model.y, "step", VARIABLES)

        center = ModelAromeArctic(longitude=15.6261, latitude=78.2232, time=STEP)
        x, y = center.x, center.y
        nearby = {
            key(x + dx, y + dy) for dx in (-1000, 0, 1000) for dy in (-1000, 1000)
        }
        assert nearby == {key(x, y)}
        assert key(x + 2500, y) != key(x, y)

    def test_a_new_model_run_does_not_see_frames_of_the_old_one(
        self, connector, thredds, redis_backend
    ):
        connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        redis_backend.delete(model_aa.META_KEY)
        forget_worker(connector)
        connector._run = "an older run"
        key_old = connector._frame_key("point", 0.0, 0.0, STEP.isoformat(), VARIABLES)
        assert connector._shared_frame(key_old) is None

    def test_keys_do_not_depend_on_the_replica(
        self, connector, thredds, redis_backend, monkeypatch
    ):
        monkeypatch.setenv("SWI_THREDDS_REPLICA_ID", "pod-a")
        connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        forget_worker(connector)
        monkeypatch.setenv("SWI_THREDDS_REPLICA_ID", "pod-b")
        connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert thredds.opens == 1

    def test_without_redis_the_process_memory_still_serves_repeats(
        self, connector, thredds, no_cache
    ):
        connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert thredds.opens == 1


class TestSingleConnection:
    def test_concurrent_reads_never_open_two_connections(
        self, connector, thredds, no_cache
    ):
        connector.get_subset.cache_clear()
        errors = []

        def read(i):
            try:
                connector.get_subset(
                    x=0.0, y=0.0, time=datetime(2026, 12, 6, i), variables=VARIABLES
                )
            except Exception as error:
                errors.append(error)

        threads = [threading.Thread(target=read, args=(i,)) for i in range(4)]
        [t.start() for t in threads]
        [t.join(5) for t in threads]
        assert errors == []
        assert thredds.peak == 1

    def test_the_lock_is_shared_through_redis_with_the_other_workers(
        self, connector, thredds, redis_backend
    ):
        other_worker = guard.acquire_lease(wait=0.1)  # holds the replica's connection
        started = time.monotonic()
        with pytest.raises(ThreddsBusy):
            with pytest.MonkeyPatch.context() as mp:
                mp.setenv("SWI_THREDDS_LOCK_WAIT", "0.2")
                connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert time.monotonic() - started < 2
        assert thredds.opens == 0
        other_worker.release()
        connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert thredds.opens == 1


class TestTimeouts:
    def test_a_hanging_open_times_out_and_the_next_request_reopens_cleanly(
        self, connector, thredds, no_cache, monkeypatch
    ):
        monkeypatch.setenv("SWI_THREDDS_LOCK_WAIT", "0.1")
        thredds.hang.set()
        started = time.monotonic()
        with pytest.raises(ThreddsTimeout):
            connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert time.monotonic() - started < 3
        assert connector.ds is None and connector._lease is None

        # The abandoned open still holds the single connection: no second one is opened.
        with pytest.raises(ThreddsBusy):
            connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert thredds.opens == 1

        # THREDDS is back: the hung call ends, frees the lock, and a fresh open works.
        thredds.hang.clear()
        thredds.unhang.set()
        monkeypatch.setenv("SWI_THREDDS_LOCK_WAIT", "2")
        frame = connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert float(frame["v"]) == 2.0

    def test_requests_fail_fast_during_the_cooldown_after_a_timeout(
        self, connector, thredds, no_cache, monkeypatch
    ):
        monkeypatch.setenv("SWI_THREDDS_FAILURE_COOLDOWN", "30")
        thredds.hang.set()
        with pytest.raises(ThreddsTimeout):
            connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        started = time.monotonic()
        with pytest.raises(ThreddsBusy):
            connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert time.monotonic() - started < 0.2

    def test_an_error_frees_the_lock_and_resets_the_handle(
        self, connector, thredds, no_cache, monkeypatch
    ):
        def broken(url):
            raise OSError("connection reset")

        monkeypatch.setattr(model_aa.xr, "open_dataset", broken)
        with pytest.raises(OSError):
            connector.get_subset(x=0.0, y=0.0, time=STEP, variables=VARIABLES)
        assert connector.ds is None
        monkeypatch.setattr(model_aa.xr, "open_dataset", thredds.open_dataset)
        connector.get_subset(
            x=0.0, y=0.0, time=STEP, variables=VARIABLES
        )  # no lock left

    def test_a_refused_location_is_not_a_connection_failure(
        self, connector, thredds, no_cache
    ):
        with pytest.raises(ValueError, match="too far"):
            connector.get_subset(x=90000.0, y=0.0, time=STEP, variables=VARIABLES)
        assert connector.ds is not None  # the handle is kept
