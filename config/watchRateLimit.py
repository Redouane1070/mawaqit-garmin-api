from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address

from config.settings import settings


if parse(settings.RATE_LIMIT).amount < 1:
    raise ValueError("RATE_LIMIT must be positive")

limiter = Limiter(
    key_func=get_remote_address,
    headers_enabled=True,
    key_prefix="mawaqit-watch-v2",
    storage_uri=settings.REDIS_URI if settings.ENABLE_REDIS else "memory://",
    in_memory_fallback_enabled=settings.ENABLE_REDIS,
)
watch_limit = limiter.shared_limit(settings.RATE_LIMIT, scope="watch-v2")
