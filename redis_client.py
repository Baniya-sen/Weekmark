import builtins
import json
import logging

import redis

from config import AppLimits, get_configs

logger = logging.getLogger(__name__)


class Cache:
    def __init__(self, redis_url: str):
        self._r: redis.Redis = redis.Redis.from_url(
            url=redis_url,
            decode_responses=True,
            socket_connect_timeout=AppLimits.redis_timeout_sec,
            socket_timeout=AppLimits.redis_timeout_sec
        )

    def get(self, key: str) -> dict | None:
        try:
            raw = self._r.get(key)
            if not isinstance(raw, str):
                return None
            return json.loads(raw)
        except (redis.RedisError, json.JSONDecodeError) as e:
            logger.warning("Cache get failed (%s): %s", key, e)
            return None

    def get_count(self, key: str) -> int:
        try:
            raw = self._r.get(key)
            return int(raw) if isinstance(raw, str) else 0
        except (redis.RedisError, ValueError) as e:
            logger.warning("Cache get count failed (%s): %s", key, e)
            return 0

    def get_counts(self, *keys: str) -> list[int]:
        if not keys:
            return []

        try:
            counts = self._r.mget(keys)
            if not isinstance(counts, list):
                return [0] * len(keys)

            valid_counts: list[int] = []
            for raw in counts:
                try:
                    valid_counts.append(int(raw) if isinstance(raw, str) else 0)
                except ValueError:
                    valid_counts.append(0)
            return valid_counts

        except redis.RedisError as e:
            logger.warning("Cache get counts failed (%s): %s", keys, e)
            return [0] * len(keys)

    def set(self, key: str, value: dict, ttl: int, nx: bool = False) -> bool:
        if ttl <= 0:
            return False

        try:
            payload = json.dumps(value)
            return bool(self._r.set(key, payload, ex=ttl, nx=nx))
        except redis.RedisError as e:
            logger.warning("Cache set failed (%s): %s", key, e)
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

    def get_set(self, key: str) -> builtins.set[str]:
        try:
            members = self._r.smembers(key)
            return members if isinstance(members, set) else set()
        except redis.RedisError as e:
            logger.warning("Cache get set failed (%s): %s", key, e)
            return set()

    def add_to_set(self, key: str, value: str, ttl: int) -> None:
        if ttl <= 0: return

        try:
            with self._r.pipeline() as pipe:
                pipe.sadd(key, value)
                pipe.expire(key, ttl)
                pipe.execute()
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
            with self._r.pipeline() as pipe:
                pipe.incr(key)
                pipe.expire(key, ttl, nx=True)
                pipe.execute()
        except redis.RedisError as e:
            logger.warning(
                "Cache increase failed (%s): %s", key, e
            )
            return

    def increase_many(self, items: list[tuple[str, int]]) -> None:
        if not items:
            return

        try:
            with self._r.pipeline() as pipe:
                for key, ttl in items:
                    pipe.incr(key)
                    pipe.expire(key, ttl, nx=True)
                pipe.execute()
        except redis.RedisError as e:
            logger.warning("Cache increase_many failed (%s): %s", items, e)
            return

    def set_key_with_set_in_pipe(
            self,
            key: str,
            value: dict,
            ttl: int,
            set_key: str,
            set_value: str,
            delete_key: str | None = None
    ) -> None:
        if ttl <= 0:
            return

        try:
            payload = json.dumps(value)
            with self._r.pipeline() as pipe:
                pipe.set(key, payload, ex=ttl)
                pipe.sadd(set_key, set_value)
                pipe.expire(set_key, ttl)
                if delete_key:
                    pipe.delete(delete_key)
                pipe.execute()
        except redis.RedisError as e:
            logger.warning(
                "Cache set key with set failed (%s), (%s), (%s): %s",
                key, set_key, set_value, e
            )
            return

    def delete_key_with_set_in_pipe(self, key: str, set_key: str, set_value: str) -> None:
        try:
            with self._r.pipeline() as pipe:
                pipe.delete(key)
                pipe.srem(set_key, set_value)
                pipe.execute()
        except redis.RedisError as e:
            logger.warning(
                "Cache delete key with set failed (%s), (%s), (%s): %s",
                key, set_key, set_value, e
            )
            return


cache = Cache(get_configs().redis_database)
