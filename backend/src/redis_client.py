"""Redis client for caching and session management."""
import redis.asyncio as aioredis
from .config import settings

# Create async Redis client
redis_client = aioredis.from_url(
    settings.redis_url,
    encoding="utf-8",
    decode_responses=True,
    max_connections=50,
)


async def get_redis():
    """Dependency for FastAPI routes to get Redis client.

    Usage:
        @app.get("/cache/{key}")
        async def get_cache(key: str, redis = Depends(get_redis)):
            value = await redis.get(key)
            return {"key": key, "value": value}
    """
    return redis_client
