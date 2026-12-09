"""Optional Redis cache. Every helper degrades to "no cache" when Redis is unavailable,
so a Redis outage never breaks a page (it only makes it slower)."""
import json
import logging
import os

import redis.asyncio as redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)

redis_client = None


async def get_redis_client():
    global redis_client
    if redis_client is None:
        redis_client = redis.from_url(
            get_settings().redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return redis_client


async def close_redis_client() -> None:
    global redis_client
    client = redis_client
    redis_client = None
    if client is None:
        return
    closer = getattr(client, "aclose", None) or client.close
    await closer()


def _drop_client() -> None:
    global redis_client
    redis_client = None


async def cache_set(key: str, value: any, expire: int = 3600):
    """Cache a value in Redis (silently skipped if Redis is down)."""
    try:
        client = await get_redis_client()
        await client.setex(key, expire, json.dumps(value, default=str))
    except Exception as exc:  # noqa: BLE001 - cache is best effort
        logger.warning("Redis cache_set failed for %s: %s", key, exc)
        _drop_client()


async def cache_get(key: str):
    """Get a value from Redis cache (None if missing or Redis is down)."""
    try:
        client = await get_redis_client()
        value = await client.get(key)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis cache_get failed for %s: %s", key, exc)
        _drop_client()
        return None
    if value:
        return json.loads(value)
    return None


async def cache_delete(key: str):
    """Delete a value from Redis cache."""
    try:
        client = await get_redis_client()
        await client.delete(key)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis cache_delete failed for %s: %s", key, exc)
        _drop_client()


async def cache_delete_pattern(pattern: str):
    """Delete all keys matching a pattern."""
    try:
        client = await get_redis_client()
        keys = [key async for key in client.scan_iter(match=pattern)]
        if keys:
            await client.delete(*keys)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis cache_delete_pattern failed for %s: %s", pattern, exc)
        _drop_client()
