"""Security middleware: security headers, rate limiting, request size limits."""

import time
import logging
from collections import defaultdict
from typing import Callable, Dict, Set

from fastapi import Request, Response, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)

# In-memory rate limit store (use Redis in production)
_rate_limit_store: Dict[str, Dict[str, float]] = defaultdict(dict)

# Suspicious paths that should never be accessed directly
SUSPICIOUS_PATHS: Set[str] = {
    "/.env",
    "/.git",
    "/config.py",
    "/settings.py",
    "/secrets",
    "/admin",
    "/phpmyadmin",
    "/wp-admin",
    "/.aws/credentials",
}

# Maximum request body size (10 MB)
MAX_BODY_SIZE = 10 * 1024 * 1024


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to all responses."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)

        # Content Security Policy
        csp = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.tailwindcss.com; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.tailwindcss.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "img-src 'self' data: https:; "
            "connect-src 'self' ws://localhost:8000 wss://localhost:8000 http://localhost:5173 https://integrate.api.nvidia.com; "
            "media-src 'self' blob:; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'none';"
        )

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = csp
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), "
            "payment=(), usb=(), magnetometer=(), gyroscope=()"
        )
        # Remove server version header
        response.headers.__delitem__("server")

        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests with bodies larger than MAX_BODY_SIZE."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_BODY_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Request body too large",
            )
        return await call_next(request)


class SuspiciousPathMiddleware(BaseHTTPMiddleware):
    """Block requests to sensitive paths (.env, .git, config files, etc.)."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path.lower()
        for suspicious in SUSPICIOUS_PATHS:
            if path.startswith(suspicious.lower()):
                logger.warning(
                    "suspicious_path_access",
                    path=request.url.path,
                    client=request.client.host if request.client else "unknown",
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Not found",
                )
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """In-memory rate limiting for auth endpoints (use Redis in production)."""

    def __init__(self, app, max_requests: int = 10, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Only rate limit auth endpoints
        path = request.url.path
        if not path.startswith("/api/v1/auth/"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        window_start = now - self.window_seconds

        key = f"auth:{client_ip}"
        store = _rate_limit_store[key]
        # Clean old entries
        store = {k: v for k, v in store.items() if v > window_start}
        _rate_limit_store[key] = store

        if len(store) >= self.max_requests:
            logger.warning(
                "rate_limit_exceeded",
                ip=client_ip,
                path=path,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Try again later.",
            )

        store[str(now)] = now
        return await call_next(request)


class SecurityLoggingMiddleware(BaseHTTPMiddleware):
    """Log security-relevant events."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path
        method = request.method

        # Log auth failures and suspicious activity
        if path.startswith("/api/v1/auth/") and method == "POST":
            logger.info(
                "auth.request",
                path=path,
                ip=client_ip,
                method=method,
            )

        response = await call_next(request)

        # Log 401, 403, 429 responses
        if response.status_code in (401, 403, 429):
            logger.warning(
                "security.response",
                path=path,
                status=response.status_code,
                ip=client_ip,
                method=method,
            )

        # Log 404 on suspicious paths
        if response.status_code == 404:
            for suspicious in SUSPICIOUS_PATHS:
                if path.lower().startswith(suspicious.lower()):
                    logger.warning(
                        "suspicious_404",
                        path=path,
                        ip=client_ip,
                    )
                    break

        return response
