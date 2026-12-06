"""One THREDDS connection at a time per replica, with deadlines.

THREDDS asks each client for a single connection. A replica (one container) runs several
uvicorn workers, so the slot is shared by all of them: a Redis lock whose key carries the
replica identity (so replicas do not wait for each other), with a TTL so a crashed worker
cannot hold it, and an owner token so only the holder releases it. Without Redis the slot
is local to the process.

A file lock was considered (no dependency, released by the OS on a crash) but a read that
hangs in a live process would then hold it for ever; a TTL lets the replica recover.
"""

import os
import socket
import threading
import time
import uuid
from typing import Callable, TypeVar

import redis
from loguru import logger

from app.utils.cache import get_cache_backend

T = TypeVar("T")

KEY_PREFIX = "swi:thredds"


class ThreddsError(Exception):
    """THREDDS could not be read. `public` is safe to show to a client."""

    status_code = 503
    public = "The forecast service is temporarily unavailable"


class ThreddsBusy(ThreddsError):
    status_code = 503
    public = "The forecast service is busy, try again shortly"


class ThreddsTimeout(ThreddsError):
    status_code = 504
    public = "The forecast service did not answer in time"


def float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


def read_timeout() -> float:
    """Deadline of one THREDDS operation (opening the dataset, or one subset read)."""
    return float_env("SWI_THREDDS_TIMEOUT", 25.0)


def open_timeout() -> float:
    """Deadline of opening the dataset (it also loads the grid, so it is the slow one)."""
    return float_env("SWI_THREDDS_OPEN_TIMEOUT", 60.0)


def lock_wait() -> float:
    """How long a request waits for the connection before answering 503."""
    return float_env("SWI_THREDDS_LOCK_WAIT", 30.0)


def lock_ttl() -> float:
    """Longest a lease lives: an open and a read, each with its own deadline, plus margin."""
    return open_timeout() + read_timeout() + 10


def replica_id() -> str:
    return (
        os.getenv("SWI_THREDDS_REPLICA_ID")
        or os.getenv("HOSTNAME")
        or socket.gethostname()
    )


class LocalSlot:
    """Process-local slot with an expiry (the fallback without Redis)."""

    def __init__(self):
        self._mutex = threading.Lock()
        self._token = None
        self._expires = 0.0

    def acquire(self, token: str, ttl: float) -> bool:
        with self._mutex:
            now = time.monotonic()
            if self._token is not None and now < self._expires:
                return False
            self._token, self._expires = token, now + ttl
            return True

    def release(self, token: str) -> bool:
        with self._mutex:
            if self._token == token:
                self._token = None
                return True
            return False

    def foreground_enter(self) -> None:
        pass

    def foreground_exit(self) -> None:
        pass

    def foreground_active(self) -> bool:
        return False


# Deletes the lock only if the caller still owns it (it may have expired and been taken).
_RELEASE = (
    "if redis.call('get', KEYS[1]) == ARGV[1] then "
    "return redis.call('del', KEYS[1]) else return 0 end"
)


class RedisSlot:
    """Slot shared by the workers of a replica through Redis."""

    def __init__(self, client, replica: str):
        self._client = client
        self._key = f"{KEY_PREFIX}:lock:{replica}"
        self._foreground_key = f"{KEY_PREFIX}:foreground:{replica}"

    def acquire(self, token: str, ttl: float) -> bool:
        return bool(self._client.set(self._key, token, nx=True, px=int(ttl * 1000)))

    def release(self, token: str) -> bool:
        return bool(self._client.eval(_RELEASE, 1, self._key, token))

    def foreground_enter(self) -> None:
        self._client.incr(self._foreground_key)
        self._client.expire(self._foreground_key, int(lock_ttl()) + 60)

    def foreground_exit(self) -> None:
        if int(self._client.decr(self._foreground_key)) <= 0:
            self._client.delete(self._foreground_key)

    def foreground_active(self) -> bool:
        return int(self._client.get(self._foreground_key) or 0) > 0


_local_slot = LocalSlot()


def get_slot():
    """The slot to use now: Redis when the cache is Redis, else the process-local one."""
    backend = get_cache_backend()
    if isinstance(backend, redis.Redis) or (
        backend is not None and hasattr(backend, "eval")
    ):
        return RedisSlot(backend, replica_id())
    return _local_slot


class Lease:
    """A held slot. A read that timed out is abandoned, not killed: its thread keeps the
    lease and releases it when it ends, so the single connection is never doubled."""

    def __init__(self, slot, token: str):
        self.slot, self.token = slot, token
        self._mutex = threading.Lock()
        self._call_done = False
        self.abandoned = False

    def release(self) -> None:
        try:
            self.slot.release(self.token)
        except Exception as error:  # the TTL frees it anyway
            logger.warning(f"THREDDS lock release failed, it will expire: {error}")


def acquire_lease(wait: float | None = None, poll: float = 0.05) -> Lease:
    """Wait for the replica's THREDDS connection. Raises ThreddsBusy after `wait` seconds."""
    wait = lock_wait() if wait is None else wait
    token = uuid.uuid4().hex
    deadline = time.monotonic() + wait
    slot = get_slot()
    while True:
        try:
            got = slot.acquire(token, lock_ttl())
        except Exception as error:
            logger.warning(f"THREDDS lock unavailable ({error}), using a local lock")
            slot = _local_slot
            got = slot.acquire(token, lock_ttl())
        if got:
            return Lease(slot, token)
        if time.monotonic() >= deadline:
            raise ThreddsBusy("THREDDS connection is in use")
        time.sleep(poll)


def run_with_deadline(lease: Lease, fn: Callable[[], T], timeout: float) -> T:
    """Run a blocking THREDDS call in a worker thread and give up after `timeout`.

    An OPeNDAP read cannot be interrupted from Python, so on timeout the thread is
    abandoned and ThreddsTimeout is raised. The lease is then handed to that thread, which
    releases it when the read finally ends (or the TTL expires), so a second connection is
    not opened while the first may still be alive. Errors of `fn` are re-raised.
    """
    outcome: dict = {}

    def target():
        try:
            outcome["value"] = fn()
        except BaseException as error:  # re-raised in the caller
            outcome["error"] = error
        finally:
            with lease._mutex:
                lease._call_done = True
                if lease.abandoned:
                    lease.release()

    thread = threading.Thread(target=target, daemon=True, name="thredds-read")
    thread.start()
    thread.join(timeout)
    with lease._mutex:
        if not lease._call_done:
            lease.abandoned = True
            raise ThreddsTimeout(f"THREDDS read exceeded {timeout:g} s")
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]
