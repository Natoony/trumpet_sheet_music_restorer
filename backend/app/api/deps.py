"""FastAPI dependencies: authentication, database, rate limiting, etc."""

import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.limiter import limiter
from app.models.user import User, APIKey, RefreshToken, SubscriptionTier
from app.utils.auth import decode_token, hash_token
from app.utils.logging import get_logger

security = HTTPBearer(auto_error=False)
logger = get_logger(__name__)

# Login attempt tracking for account lockout (Redis-backed in production via slowapi)
_LOGIN_MAX_ATTEMPTS = 5
_LOGIN_LOCKOUT_SECONDS = 900  # 15 minutes

# In-memory login attempt tracking (fallback if Redis unavailable)
_login_attempts: dict[str, list[float]] = {}


def check_login_rate_limit(identifier: str) -> None:
    """Check login attempt rate limit and lockout. Raises HTTPException if locked."""
    import time

    now = time.time()
    window_start = now - _LOGIN_LOCKOUT_SECONDS
    attempts = _login_attempts.get(identifier, [])
    # Clean old attempts
    attempts = [t for t in attempts if t > window_start]
    _login_attempts[identifier] = attempts

    if len(attempts) >= _LOGIN_MAX_ATTEMPTS:
        logger.warning(
            "login_lockout",
            identifier=identifier,
            attempts=len(attempts),
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Account temporarily locked.",
        )


def record_login_attempt(identifier: str, success: bool) -> None:
    """Record a login attempt for lockout tracking."""
    import time

    if success:
        _login_attempts.pop(identifier, None)
    else:
        now = time.time()
        _login_attempts.setdefault(identifier, []).append(now)


def get_upload_rate_limit(user: Optional[User]) -> str:
    """Get the appropriate upload rate limit based on user tier."""
    if user and user.tier == SubscriptionTier.PRO:
        return f"{settings.RATE_LIMIT_UPLOADS_PER_DAY_PRO}/day"
    if user and user.tier == SubscriptionTier.FREE:
        return f"{settings.RATE_LIMIT_UPLOADS_PER_DAY_FREE}/day"
    return f"{settings.RATE_LIMIT_UPLOADS_PER_MINUTE}/minute"


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Get current authenticated user from JWT access token."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_token(credentials.credentials)
        if payload.type != "access":
            raise ValueError("Invalid token type")
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await db.get(User, payload.sub)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    return user


async def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    """Get current user if authenticated, otherwise None."""
    if not credentials:
        return None
    try:
        return await get_current_user(credentials, db)
    except HTTPException:
        return None


async def get_current_user_from_api_key(
    api_key: Optional[str] = Header(None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticate via API key."""
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key required",
        )

    key_hash = hash_token(api_key)
    result = await db.execute(
        select(APIKey).where(APIKey.key_hash == key_hash, APIKey.revoked_at.is_(None))
    )
    api_key_obj = result.scalar_one_or_none()

    if not api_key_obj:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )

    if api_key_obj.expires_at and api_key_obj.expires_at < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key expired",
        )

    user = await db.get(User, api_key_obj.user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account inactive",
        )

    # Update last used
    api_key_obj.last_used_at = datetime.now(timezone.utc)
    await db.commit()

    return user


async def require_tier(
    required_tiers: list[SubscriptionTier],
    user: User = Depends(get_current_user),
) -> User:
    """Require user to have one of the specified subscription tiers."""
    if user.tier not in required_tiers:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires subscription tier: {', '.join(t.value for t in required_tiers)}",
        )
    return user


def require_pro(user: User = Depends(get_current_user)) -> User:
    """Require Pro tier or higher."""
    return require_tier([SubscriptionTier.PRO, SubscriptionTier.TEAM, SubscriptionTier.ENTERPRISE])(user)


def require_team(user: User = Depends(get_current_user)) -> User:
    """Require Team tier or higher."""
    return require_tier([SubscriptionTier.TEAM, SubscriptionTier.ENTERPRISE])(user)


def get_client_ip(request: Request) -> str:
    """Get client IP address, handling proxies."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
