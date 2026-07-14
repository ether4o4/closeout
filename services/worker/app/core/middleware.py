"""Security middleware: headers/CSP, rate limiting, and CSRF enforcement."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config import get_settings
from app.core.security import valid_csrf_token

settings = get_settings()

# CSRF-exempt endpoints (no session yet or safe): login/register/status.
CSRF_EXEMPT = {"/api/auth/login", "/api/auth/register", "/api/auth/status"}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
            "connect-src 'self'; img-src 'self' data:"
        )
        if settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[str, deque] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        ip = request.client.host if request.client else "unknown"
        path = request.url.path
        # Only the brute-force-sensitive credential endpoints get the strict
        # limit; frequently-polled reads (status/me) use the normal API limit.
        is_auth = request.method == "POST" and path in (
            "/api/auth/login", "/api/auth/register", "/api/auth/vault/unlock",
        )
        limit = settings.auth_rate_limit_max_requests if is_auth else settings.rate_limit_max_requests
        window = settings.rate_limit_window_seconds
        key = f"{ip}:{'auth' if is_auth else 'api'}"
        now = time.time()
        dq = self._hits[key]
        while dq and dq[0] < now - window:
            dq.popleft()
        if len(dq) >= limit:
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
        dq.append(now)
        return await call_next(request)


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return await call_next(request)
        path = request.url.path
        if not path.startswith("/api") or path in CSRF_EXEMPT:
            return await call_next(request)
        header = request.headers.get("x-csrf-token")
        cookie = request.cookies.get("closeout_csrf")
        if not header or header != cookie or not valid_csrf_token(header):
            return JSONResponse(status_code=403, content={"detail": "CSRF validation failed"})
        return await call_next(request)
