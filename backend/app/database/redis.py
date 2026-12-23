import time
from threading import Lock

import redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.logging import logger


class InMemoryTTLStore:
    """Thread-safe TTL cache used strictly when ALLOW_DEV_FALLBACKS=true without Redis daemon."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._store: dict[str, tuple[str, float]] = {}

    def _purge_expired(self, key: str) -> None:
        entry = self._store.get(key)
        if entry and entry[1] < time.time():
            del self._store[key]

    def set_ex(self, key: str, ttl_seconds: int, value: str) -> None:
        with self._lock:
            self._store[key] = (value, time.time() + max(ttl_seconds, 1))

    def get(self, key: str) -> str | None:
        with self._lock:
            self._purge_expired(key)
            entry = self._store.get(key)
            return entry[0] if entry else None

    def delete(self, key: str) -> int:
        with self._lock:
            return 1 if self._store.pop(key, None) is not None else 0

    def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        with self._lock:
            self._purge_expired(key)
            entry = self._store.get(key)
            if entry is None:
                self._store[key] = ("1", time.time() + max(ttl_seconds, 1))
                return 1
            new_val = int(entry[0]) + 1
            self._store[key] = (str(new_val), entry[1])
            return new_val


    def clear(self) -> None:
        with self._lock:
            self._store.clear()


class RedisStore:
    def __init__(self) -> None:
        self._client: redis.Redis | None = None
        self._fallback = InMemoryTTLStore()
        self._using_fallback = False

    def reset_fallback_for_tests(self) -> None:
        self._fallback.clear()

    def connect(self) -> None:
        settings = get_settings()
        try:
            client = redis.Redis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            client.ping()
            self._client = client
            self._using_fallback = False
            logger.info("Connected to Redis cache and session store.")
        except RedisError as exc:
            if settings.ALLOW_DEV_FALLBACKS:
                self._client = None
                self._using_fallback = True
                logger.warning("Redis unavailable; using dev TTL fallback store: %s", exc)
            else:
                logger.error("Redis connection failed: %s", exc)
                raise

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _ensure_connected(self) -> None:
        if self._client is None and not self._using_fallback:
            self.connect()

    def set_ex(self, key: str, ttl_seconds: int, value: str) -> None:
        self._ensure_connected()
        if self._client is not None:
            self._client.setex(key, max(ttl_seconds, 1), value)
        else:
            self._fallback.set_ex(key, ttl_seconds, value)

    def get(self, key: str) -> str | None:
        self._ensure_connected()
        if self._client is not None:
            return self._client.get(key)
        return self._fallback.get(key)

    def delete(self, key: str) -> int:
        self._ensure_connected()
        if self._client is not None:
            return int(self._client.delete(key))
        return self._fallback.delete(key)

    def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        self._ensure_connected()
        if self._client is not None:
            pipe = self._client.pipeline()
            pipe.incr(key)
            pipe.expire(key, max(ttl_seconds, 1), nx=True)
            results = pipe.execute()
            return int(results[0])
        return self._fallback.incr_with_ttl(key, ttl_seconds)

    # Token & Session Helpers
    def blacklist_access_jti(self, jti: str, ttl_seconds: int) -> None:
        self.set_ex(f"auth:blacklist:access:{jti}", ttl_seconds, "1")

    def is_access_jti_blacklisted(self, jti: str) -> bool:
        return self.get(f"auth:blacklist:access:{jti}") is not None

    def store_refresh_jti(self, jti: str, user_id: str, ttl_seconds: int) -> None:
        self.set_ex(f"auth:refresh:{jti}", ttl_seconds, user_id)

    def consume_refresh_jti(self, jti: str) -> str | None:
        """Validate and atomically revoke a refresh token JTI for rotation."""
        key = f"auth:refresh:{jti}"
        self._ensure_connected()
        if self._client is not None:
            val = self._client.getdel(key)
            return val
        val = self._fallback.get(key)
        if val is not None:
            self._fallback.delete(key)
        return val

    def revoke_refresh_jti(self, jti: str) -> None:
        self.delete(f"auth:refresh:{jti}")

    def check_health(self) -> dict[str, str]:
        if self._client is not None:
            try:
                self._client.ping()
                return {"status": "connected", "mode": "redis"}
            except RedisError:
                return {"status": "degraded", "mode": "redis"}
        if self._using_fallback:
            return {"status": "fallback", "mode": "memory"}
        return {"status": "disconnected", "mode": "redis"}


redis_store = RedisStore()
