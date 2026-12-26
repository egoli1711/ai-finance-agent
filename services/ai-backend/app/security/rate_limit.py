"""Bellek içi thread-safe kayan pencere (sliding-window) hız sınırlayıcı."""

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings
from app.security.auth import AuthenticatedUser, get_current_user

_WINDOW_SECONDS = 60.0


class RateLimiter:
    """Kullanıcı (veya istemci IP) bazlı bellek içi sliding-window hız sınırlayıcı."""

    def __init__(
        self,
        requests_per_minute: int = 30,
        *,
        window_seconds: float = _WINDOW_SECONDS,
        clock: Callable[[], float] | None = None,
    ) -> None:
        if requests_per_minute < 1:
            raise ValueError("requests_per_minute en az 1 olmalıdır.")
        if window_seconds <= 0:
            raise ValueError("window_seconds pozitif olmalıdır.")
        self.requests_per_minute = requests_per_minute
        self.window_seconds = window_seconds
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str) -> tuple[bool, int]:
        """İsteğe izin verilip verilmeyeceğini ve `Retry-After` saniye değerini döndürür."""
        now = self._clock()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.requests_per_minute:
                oldest = bucket[0]
                retry_after = max(1, math.ceil((oldest + self.window_seconds) - now))
                return False, retry_after

            bucket.append(now)
            # Boşalmış kovaları hafifçe temizle (bellek büyümesini önler)
            if len(self._buckets) > 1000:
                stale_keys = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
                for stale_key in stale_keys:
                    del self._buckets[stale_key]
            return True, 0

    def reset(self) -> None:
        """Tüm hız sınırı sayaçlarını temizler (test yardımcısı)."""
        with self._lock:
            self._buckets.clear()


@lru_cache(maxsize=8)
def _get_cached_limiter(requests_per_minute: int) -> RateLimiter:
    return RateLimiter(requests_per_minute=requests_per_minute)


def get_rate_limiter(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RateLimiter:
    """FastAPI bağımlılığı olarak yapılandırılmış `RateLimiter` örneğini döndürür."""
    return _get_cached_limiter(settings.rate_limit_rpm)


def resolve_rate_limit_key(
    request: Request,
    current_user: AuthenticatedUser | None = None,
) -> str:
    """Doğrulanmış kullanıcı kimliği veya yedek olarak istemci IP adresi anahtarı üretir."""
    if current_user is not None:
        return f"user:{current_user.user_id}"
    client_host = request.client.host if request.client is not None else "unknown"
    return f"ip:{client_host}"


def enforce_rate_limit(
    request: Request,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> None:
    """Kullanıcı bazlı hız sınırını uygular; aşımda 429 ve `Retry-After` döndürür."""
    key = resolve_rate_limit_key(request, current_user)
    allowed, retry_after = limiter.check(key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Çok fazla istek gönderildi. Lütfen kısa bir süre sonra tekrar deneyin.",
            headers={"Retry-After": str(retry_after)},
        )
