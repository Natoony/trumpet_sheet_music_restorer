"""Security middleware: security headers, rate limiting, request size limits."""

from typing import Callable, Set

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.utils.logging import get_logger

logger = get_logger(__name__)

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

# The upload limit, plus room for the other form fields
MAX_BODY_SIZE = (settings.MAX_UPLOAD_SIZE_MB + 1) * 1024 * 1024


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
        if "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "Content-Length required"}, status.HTTP_411_LENGTH_REQUIRED)
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_BODY_SIZE:
            return JSONResponse({"detail": "Request body too large"}, status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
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
                return JSONResponse({"detail": "Not found"}, status.HTTP_404_NOT_FOUND)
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
