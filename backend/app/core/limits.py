import redis
from fastapi import HTTPException

from app.core.config import get_settings

client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=2, socket_connect_timeout=2)


def rate_limit(key: str, limit: int, seconds: int) -> None:
    """Fixed window counter. If Redis is down we refuse, because these guard sensitive actions."""
    name = f"rl:{key}"
    try:
        pipe = client.pipeline()
        pipe.set(name, 0, ex=seconds, nx=True)
        pipe.incr(name)
        count = pipe.execute()[1]
    except redis.RedisError as exc:
        raise HTTPException(503, "Please try again in a moment") from exc
    if count > limit:
        raise HTTPException(429, "Too many attempts. Please wait and try again.")
