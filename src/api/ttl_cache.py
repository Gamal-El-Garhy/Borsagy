from collections.abc import Hashable
from copy import deepcopy
from threading import RLock
from time import monotonic


class TTLCache:
    """Small bounded, thread-safe cache for API response values."""

    def __init__(self, ttl_seconds: float = 180.0, max_entries: int = 512) -> None:
        if ttl_seconds <= 0 or max_entries <= 0:
            raise ValueError("TTL and max_entries must be positive")
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._entries: dict[Hashable, tuple[float, object]] = {}
        self._lock = RLock()

    def get(self, key: Hashable) -> object | None:
        now = monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if now >= entry[0]:
                del self._entries[key]
                return None
            return deepcopy(entry[1])

    def set(self, key: Hashable, value: object) -> None:
        now = monotonic()
        with self._lock:
            expired_keys = [
                cached_key
                for cached_key, (expires_at, _) in self._entries.items()
                if now >= expires_at
            ]
            for expired_key in expired_keys:
                del self._entries[expired_key]
            if key not in self._entries and len(self._entries) >= self.max_entries:
                oldest_key = min(
                    self._entries,
                    key=lambda cached_key: self._entries[cached_key][0],
                )
                del self._entries[oldest_key]
            self._entries[key] = (now + self.ttl_seconds, deepcopy(value))
