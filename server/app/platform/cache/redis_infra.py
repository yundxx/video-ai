from __future__ import annotations

import hashlib
import time
from functools import lru_cache
from typing import Optional, Tuple

import redis

from app.config import get_settings
from app.shared_kernel.errors import InfrastructureError


class RedisInfrastructure:
    """Rate-limit and ephemeral cache only. Redis is never authoritative for budget balances."""

    def __init__(self, url: str, key_prefix: str, socket_timeout: float = 2.0) -> None:
        self._url = url
        self._prefix = key_prefix.rstrip(":")
        self._timeout = socket_timeout
        self._client: Optional[redis.Redis] = None

    @property
    def client(self) -> redis.Redis:
        if self._client is None:
            self._client = redis.Redis.from_url(
                self._url,
                decode_responses=True,
                socket_connect_timeout=self._timeout,
                socket_timeout=self._timeout,
            )
        return self._client

    def _key(self, namespace: str, key: str) -> str:
        return f"{self._prefix}:{namespace}:{key}"

    def _call(self, func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except redis.RedisError as exc:
            raise InfrastructureError("Redis 暂不可用", code="redis_unavailable") from exc

    def ping(self) -> bool:
        return bool(self._call(self.client.ping))

    def hit(self, namespace: str, discriminator: str, limit: int, window_seconds: int) -> Tuple[bool, int]:
        """Increment a fixed-window counter atomically; return (allowed, retry_after_seconds)."""

        digest = hashlib.sha256(discriminator.encode("utf-8")).hexdigest()[:32]
        key = self._key(namespace, digest)
        pipe = self.client.pipeline(transaction=True)
        try:
            pipe.incr(key)
            pipe.ttl(key)
            count, ttl = pipe.execute()
            if int(ttl) < 0:
                self.client.expire(key, window_seconds)
                ttl = window_seconds
        except redis.RedisError as exc:
            raise InfrastructureError("Redis 暂不可用", code="redis_unavailable") from exc
        count = int(count)
        return count <= limit, max(1, int(ttl))

    def cache_set(self, key: str, value: str, ttl_seconds: int = 30) -> None:
        self._call(self.client.setex, self._key("cache", key), ttl_seconds, value)

    def cache_get(self, key: str) -> Optional[str]:
        return self._call(self.client.get, self._key("cache", key))

    def cache_delete(self, key: str) -> None:
        self._call(self.client.delete, self._key("cache", key))

    def monotonic(self) -> float:
        return time.monotonic()


@lru_cache(maxsize=4)
def get_redis_infrastructure() -> RedisInfrastructure:
    settings = get_settings()
    return RedisInfrastructure(settings.redis_url, settings.redis_key_prefix)
