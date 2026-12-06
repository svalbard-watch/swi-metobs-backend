"""A small in-memory stand-in for the parts of redis.Redis the app uses (decoded strings)."""

import threading
import time


class FakeRedis:
    def __init__(self):
        self._data = {}
        self._mutex = threading.Lock()
        self.calls = []

    def _alive(self, key):
        item = self._data.get(key)
        if item is None:
            return None
        if item[1] is not None and time.monotonic() >= item[1]:
            del self._data[key]
            return None
        return item

    def ping(self):
        return True

    def get(self, key):
        with self._mutex:
            item = self._alive(key)
            return item[0] if item else None

    def set(self, key, value, nx=False, ex=None, px=None):
        with self._mutex:
            self.calls.append(("set", key))
            if nx and self._alive(key):
                return None
            ttl = ex if ex is not None else (px / 1000 if px is not None else None)
            self._data[key] = (value, None if ttl is None else time.monotonic() + ttl)
            return True

    def setex(self, key, ttl, value):
        return self.set(key, value, ex=ttl)

    def delete(self, key):
        with self._mutex:
            return 1 if self._data.pop(key, None) else 0

    def incr(self, key):
        with self._mutex:
            item = self._alive(key)
            value = int(item[0]) + 1 if item else 1
            self._data[key] = (str(value), item[1] if item else None)
            return value

    def decr(self, key):
        with self._mutex:
            item = self._alive(key)
            value = int(item[0]) - 1 if item else -1
            self._data[key] = (str(value), item[1] if item else None)
            return value

    def expire(self, key, ttl):
        with self._mutex:
            item = self._alive(key)
            if item:
                self._data[key] = (item[0], time.monotonic() + ttl)
                return True
            return False

    def eval(self, script, numkeys, *args):
        """Only the owner-checked delete script of the THREDDS lock is supported."""
        key, token = args[0], args[1]
        with self._mutex:
            item = self._alive(key)
            if item and item[0] == token:
                del self._data[key]
                return 1
            return 0
