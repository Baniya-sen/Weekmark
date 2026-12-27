import json
import logging

import redis

from config import AppLimits, get_configs

logger = logging.getLogger(__name__)


class Cache:
    def __init__(self, redis_url: str):
        self._r: redis.Redis = redis.from_url(
            url=redis_url,
            decode_responses=True,
            socket_connect_timeout=AppLimits.redis_timeout_sec,
            socket_timeout=AppLimits.redis_timeout_sec
        )

    def get(self, key: str) -> dict | None:
        try:
            raw = self._r.get(key)
            return json.loads(raw) if raw else None
        except (redis.RedisError, json.JSONDecodeError) as e:
            logger.warning("Cache get failed (%s): %s", key, e)
            return None

    def get_count(self, key: str) -> int:
        try:
            raw = self._r.get(key)
            return int(raw) if raw else 0
        except (redis.RedisError, json.JSONDecodeError) as e:
            logger.warning("Cache get count failed (%s): %s", key, e)
            return 0

    def set(self, key: str, value: dict, ttl: int, nx: bool = False) -> bool:
        if ttl <= 0: return False

        try:
            value = json.dumps(value)
            return bool(self._r.set(key, value, ex=ttl, nx=nx))
        except redis.RedisError as e:
            logger.warning(
                "Cache set failed (%s): (%s): %s", key, value, e
            )
            return True

    def delete(self, *keys: str) -> None:
        if not keys: return

        try:
            self._r.delete(*keys)
        except redis.RedisError as e:
            logger.warning(
                "Cache delete failed (%s): %s", keys, e
            )
            return

    def get_set(self, key: str) -> "set[str]":
        try:
            return self._r.smembers(key)
        except redis.RedisError as e:
            logger.warning("Cache get set failed (%s): %s", key, e)
            return set()

    def add_to_set(self, key: str, value: str, ttl: int) -> None:
        if ttl <= 0: return

        try:
            self._r.sadd(key, value)
            self._r.expire(key, ttl)
        except redis.RedisError as e:
            logger.warning(
                "Cache set add failed (%s): (%s): %s", key, value, e
            )
            return

    def remove_from_set(self, key: str, value: str) -> None:
        try:
            self._r.srem(key, value)
        except redis.RedisError as e:
            logger.warning(
                "Cache set remove failed (%s): (%s): %s", key, value, e
            )
            return

    def increase(self, key: str, ttl: int):
        try:
            count = self._r.incr(key)
            if count == 1:
                self._r.expire(key, ttl)
        except redis.RedisError as e:
            logger.warning(
                "Cache increase failed (%s): %s", key, e
            )
            return


cache = Cache(get_configs().redis_database)
