"""Sliding-window rate limiter supporting Redis in production and in-memory fallback."""

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional, Tuple

from fastapi import Request, status
from fastapi.responses import JSONResponse
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_AI_AND_AUTH_PREFIXES = (
    "/api/v1/auth/",
    "/api/v1/analysis/",
    "/api/v1/optimization/",
    "/api/v1/interview-prep/",
    "/api/v1/workflows/",
)


class SlidingWindowRateLimiter:
    """Thread-safe sliding window rate limiter backed by Redis or local memory."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._redis: Optional[Redis] = None
        if settings.REDIS_URL:
            try:
                self._redis = Redis.from_url(
                    settings.REDIS_URL,
                    decode_responses=True,
                    socket_connect_timeout=1.5,
                    socket_timeout=1.5,
                )
            except Exception as exc:
                logger.warning("Redis client init failed; using memory limiter: %s", exc)
                self._redis = None

    def _select_limit(self, path: str) -> Tuple[str, int]:
        if any(path.startswith(prefix) for prefix in _AI_AND_AUTH_PREFIXES):
            return "ai_auth", self.settings.RATE_LIMIT_AI_REQUESTS_PER_MINUTE
        return "general", self.settings.RATE_LIMIT_REQUESTS_PER_MINUTE

    def is_allowed(self, client_key: str, path: str) -> Tuple[bool, int, int]:
        """Return (allowed, limit, retry_after_seconds)."""
        bucket_name, limit = self._select_limit(path)
        if limit <= 0:
            return True, limit, 0

        window_seconds = 60
        key = f"rl:{bucket_name}:{client_key}"
        now = time.time()

        if self._redis is not None:
            try:
                cutoff = now - window_seconds
                pipe = self._redis.pipeline()
                pipe.zremrangebyscore(key, 0, cutoff)
                pipe.zcard(key)
                pipe.zadd(key, {f"{now}:{threading.get_ident()}": now})
                pipe.expire(key, window_seconds + 5)
                _, current_count, _, _ = pipe.execute()
                if int(current_count) >= limit:
                    return False, limit, window_seconds
                return True, limit, 0
            except RedisError as exc:
                logger.warning("Redis rate-limit fallback to memory: %s", exc)

        with self._lock:
            q = self._buckets[key]
            cutoff = now - window_seconds
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                return False, limit, retry_after
            q.append(now)
            return True, limit, 0

    def reset(self) -> None:
        """Clear in-memory rate-limit counters (useful in tests)."""
        with self._lock:
            self._buckets.clear()


def extract_client_identifier(request: Request) -> str:
    """Identify caller by forwarded IP or socket host."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit_exceeded_response(limit: int, retry_after: int) -> JSONResponse:
    """Return consistent 429 JSON payload with Retry-After header."""
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        headers={"Retry-After": str(retry_after)},
        content={
            "error": {
                "code": "RATE_LIMIT_EXCEEDED",
                "message": f"Rate limit exceeded ({limit} requests/minute). Try again in {retry_after}s.",
            }
        },
    )
