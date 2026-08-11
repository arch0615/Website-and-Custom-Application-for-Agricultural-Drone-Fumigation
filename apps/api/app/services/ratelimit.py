"""Token-bucket rate limiting backed by Redis, with an in-process fallback."""

from __future__ import annotations

import contextlib
import threading
import time
from collections import defaultdict
from typing import Any

from app.core.config import settings
from app.core.errors import RateLimitError
from app.core.logging import get_logger

logger = get_logger(__name__)

_local_buckets: dict[str, list[float]] = defaultdict(list)
_lock = threading.Lock()
_redis_client = None
_redis_checked = False


def _get_redis() -> Any:  # redis is an optional runtime dependency
    global _redis_client, _redis_checked
    if _redis_checked:
        return _redis_client
    _redis_checked = True
    try:
        import redis

        client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1)
        client.ping()
        _redis_client = client
    except Exception as exc:
        logger.warning("redis_unavailable_local_ratelimit", extra={"error": str(exc)})
        _redis_client = None
    return _redis_client


def hit(key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
    """Register one request. Returns (allowed, remaining)."""
    client = _get_redis()
    if client is not None:
        try:
            pipe = client.pipeline()
            pipe.incr(key, 1)
            pipe.expire(key, window_seconds, nx=True)
            count = int(pipe.execute()[0])
            return count <= limit, max(limit - count, 0)
        except Exception as exc:
            logger.warning("redis_ratelimit_failed", extra={"error": str(exc)})

    now = time.time()
    with _lock:
        bucket = [t for t in _local_buckets[key] if now - t < window_seconds]
        bucket.append(now)
        _local_buckets[key] = bucket
        count = len(bucket)
    return count <= limit, max(limit - count, 0)


def enforce(key: str, limit: int, window_seconds: int, message: str | None = None) -> None:
    allowed, _ = hit(key, limit, window_seconds)
    if not allowed:
        raise RateLimitError(
            message or "Demasiadas solicitudes. Inténtelo de nuevo más tarde.",
            details={"limit": limit, "window_seconds": window_seconds},
        )


def enforce_login(ip: str, email: str) -> None:
    enforce(
        f"rl:login:ip:{ip}",
        settings.RATE_LIMIT_LOGIN_PER_MINUTE,
        60,
        "Demasiados intentos de acceso. Espere un minuto.",
    )
    enforce(
        f"rl:login:email:{email.lower()}",
        settings.RATE_LIMIT_LOGIN_PER_MINUTE,
        60,
        "Demasiados intentos de acceso para esta cuenta.",
    )


def enforce_public_form(ip: str) -> None:
    enforce(
        f"rl:form:{ip}",
        settings.RATE_LIMIT_PUBLIC_FORM_PER_HOUR,
        3600,
        "Ha enviado demasiadas solicitudes. Inténtelo de nuevo dentro de una hora.",
    )


def reset(key: str) -> None:
    client = _get_redis()
    if client is not None:
        # Best effort: never fail a request because a counter could not be cleared.
        with contextlib.suppress(Exception):
            client.delete(key)
    with _lock:
        _local_buckets.pop(key, None)
