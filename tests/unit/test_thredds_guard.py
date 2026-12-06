import threading
import time

import pytest

import app.utils.cache as cache_module
from app.utils import thredds_guard as guard
from app.utils.thredds_guard import (
    LocalSlot,
    RedisSlot,
    ThreddsBusy,
    ThreddsTimeout,
    acquire_lease,
    run_with_deadline,
)
from tests.unit.fake_redis import FakeRedis


@pytest.fixture(params=["local", "redis"])
def slot(request):
    return LocalSlot() if request.param == "local" else RedisSlot(FakeRedis(), "pod-a")


class TestSlot:
    def test_only_one_holder_at_a_time(self, slot):
        assert slot.acquire("a", 5)
        assert not slot.acquire("b", 5)

    def test_only_the_owner_releases(self, slot):
        slot.acquire("a", 5)
        assert not slot.release("b")
        assert not slot.acquire("c", 5)
        assert slot.release("a")
        assert slot.acquire("c", 5)

    def test_the_lock_expires_so_a_crashed_holder_cannot_keep_it(self, slot):
        slot.acquire("a", 0.05)
        time.sleep(0.1)
        assert slot.acquire("b", 5)
        # the first holder wakes up late: it must not free the new holder's lock
        assert not slot.release("a")
        assert not slot.acquire("c", 5)

    def test_replicas_do_not_share_a_lock(self):
        client = FakeRedis()
        assert RedisSlot(client, "pod-a").acquire("a", 5)
        assert RedisSlot(client, "pod-b").acquire("b", 5)
        assert not RedisSlot(client, "pod-a").acquire("c", 5)

    def test_workers_of_a_replica_share_the_lock(self):
        client = FakeRedis()
        assert RedisSlot(client, "pod-a").acquire("worker 1", 5)
        assert not RedisSlot(client, "pod-a").acquire("worker 2", 5)

    def test_foreground_counter_is_shared_and_never_negative(self):
        client = FakeRedis()
        one, two = RedisSlot(client, "p"), RedisSlot(client, "p")
        one.foreground_enter()
        assert two.foreground_active()
        one.foreground_exit()
        one.foreground_exit()
        assert not two.foreground_active()


class TestSlotSelection:
    def test_redis_when_the_cache_is_redis(self, monkeypatch):
        monkeypatch.setattr(guard, "get_cache_backend", lambda: FakeRedis())
        monkeypatch.setenv("SWI_THREDDS_REPLICA_ID", "pod-x")
        slot = guard.get_slot()
        assert isinstance(slot, RedisSlot)
        assert slot._key == "swi:thredds:lock:pod-x"

    @pytest.mark.parametrize("backend", [None, cache_module.MemoryCache()])
    def test_local_without_redis(self, monkeypatch, backend):
        monkeypatch.setattr(guard, "get_cache_backend", lambda: backend)
        assert isinstance(guard.get_slot(), LocalSlot)

    def test_a_failing_redis_falls_back_to_the_local_lock(self, monkeypatch):
        class Broken(FakeRedis):
            def set(self, *a, **k):
                raise ConnectionError("down")

        monkeypatch.setattr(guard, "get_cache_backend", lambda: Broken())
        monkeypatch.setattr(guard, "_local_slot", LocalSlot())
        lease = acquire_lease(wait=0.1)
        assert isinstance(lease.slot, LocalSlot)


class TestLease:
    @pytest.fixture(autouse=True)
    def local(self, monkeypatch):
        monkeypatch.setattr(guard, "get_cache_backend", lambda: None)
        monkeypatch.setattr(guard, "_local_slot", LocalSlot())

    def test_a_second_request_waits_then_gets_busy(self):
        first = acquire_lease(wait=0.1)
        with pytest.raises(ThreddsBusy):
            acquire_lease(wait=0.1)
        first.release()
        acquire_lease(wait=0.1)

    def test_mutual_exclusion_between_threads(self):
        inside, peak = [0], [0]
        guardrail = threading.Lock()

        def worker():
            lease = acquire_lease(wait=5)
            with guardrail:
                inside[0] += 1
                peak[0] = max(peak[0], inside[0])
            time.sleep(0.02)
            with guardrail:
                inside[0] -= 1
            lease.release()

        threads = [threading.Thread(target=worker) for _ in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert peak[0] == 1


class TestDeadline:
    @pytest.fixture(autouse=True)
    def local(self, monkeypatch):
        monkeypatch.setattr(guard, "get_cache_backend", lambda: None)
        monkeypatch.setattr(guard, "_local_slot", LocalSlot())

    def test_returns_the_value_and_reraises_errors(self):
        lease = acquire_lease(wait=0.1)
        assert run_with_deadline(lease, lambda: 42, 1) == 42
        with pytest.raises(KeyError):
            run_with_deadline(lease, lambda: {}["x"], 1)

    def test_a_hanging_read_times_out_and_the_lock_is_freed_when_it_ends(self):
        release = threading.Event()
        lease = acquire_lease(wait=0.1)

        started = time.monotonic()
        with pytest.raises(ThreddsTimeout):
            run_with_deadline(lease, lambda: release.wait(10), 0.1)
        assert time.monotonic() - started < 2

        # The abandoned read may still hold the connection: nobody else opens one...
        with pytest.raises(ThreddsBusy):
            acquire_lease(wait=0.1)
        # ...until it ends, which frees the lock.
        release.set()
        deadline = time.monotonic() + 2
        while True:
            try:
                acquire_lease(wait=0.05)
                break
            except ThreddsBusy:
                assert time.monotonic() < deadline

    def test_a_read_that_never_ends_frees_the_lock_through_the_ttl(self, monkeypatch):
        monkeypatch.setenv("SWI_THREDDS_TIMEOUT", "0.05")
        monkeypatch.setattr(guard, "lock_ttl", lambda: 0.3)
        forever = threading.Event()
        lease = acquire_lease(wait=0.1)
        with pytest.raises(ThreddsTimeout):
            run_with_deadline(lease, lambda: forever.wait(10), 0.05)
        acquire_lease(wait=2)
        forever.set()
