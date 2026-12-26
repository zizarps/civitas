import logging
import time

from redis.exceptions import RedisError

from app.core.errors import TooManyRequests
from app.core.redis import get_redis

logger = logging.getLogger("civitas")


async def hit(key: str, limit: int, window_seconds: int = 60) -> None:
    """Fixed-window counter. Raises when the limit is exceeded.

    If Redis is down the request is allowed: losing the operations center
    would be worse than losing the limiter. The failure is logged.
    """
    bucket = f"civitas:rate:{key}:{int(time.time()) // window_seconds}"
    try:
        async with get_redis().pipeline(transaction=True) as pipe:
            pipe.incr(bucket)
            pipe.expire(bucket, window_seconds * 2)
            count, _ = await pipe.execute()
    except RedisError:
        logger.exception("Rate limiter unavailable")
        return
    if count > limit:
        raise TooManyRequests(
            "rate_limited", "Demasiadas solicitudes. Espera un minuto y vuelve a intentarlo."
        )
