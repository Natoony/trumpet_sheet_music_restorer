"""Authentication utilities: password hashing, JWT, token management."""

import hashlib
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from jose import jwt
from passlib.context import CryptContext
from pydantic import ValidationError

from app.config import settings
from app.schemas.user import TokenPayload

# Use bcrypt + argon2 for password hashing (argon2 preferred)
pwd_context = CryptContext(
    schemes=["argon2", "bcrypt"],
    deprecated="auto",
)


def hash_password(password: str) -> str:
    """Hash a password using argon2 (fallback to bcrypt)."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a hashed password."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: int, expires_delta: Optional[timedelta] = None) -> Tuple[str, str]:
    """Create a JWT access token. Returns (token, jti)."""
    jti = secrets.token_urlsafe(16)
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))

    payload = TokenPayload(
        sub=user_id,
        exp=int(expire.timestamp()),
        iat=int(now.timestamp()),
        type="access",
        jti=jti,
    )
    token = jwt.encode({**payload.model_dump(), "sub": str(user_id)}, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return token, jti


def create_refresh_token(user_id: int, expires_delta: Optional[timedelta] = None) -> Tuple[str, str]:
    """Create a JWT refresh token. Returns (token, jti)."""
    jti = secrets.token_urlsafe(16)
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))

    payload = TokenPayload(
        sub=user_id,
        exp=int(expire.timestamp()),
        iat=int(now.timestamp()),
        type="refresh",
        jti=jti,
    )
    token = jwt.encode({**payload.model_dump(), "sub": str(user_id)}, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return token, jti


def decode_token(token: str) -> TokenPayload:
    """Decode and validate a JWT token."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return TokenPayload(**payload)
    except jwt.ExpiredSignatureError:
        raise ValueError("Token has expired")
    except jwt.JWTError as e:
        raise ValueError(f"Invalid token: {e}")


def hash_token(token: str) -> str:
    """Create salted SHA-256 hash of a token for storage.
    
    Uses a static salt derived from the SECRET_KEY for determinism
    without storing per-token salts separately.
    """
    salt = settings.SECRET_KEY[:32].encode()
    return hashlib.sha256(salt + token.encode()).hexdigest()


def generate_api_key() -> Tuple[str, str, str]:
    """Generate a new API key. Returns (full_key, prefix, hash)."""
    # Format: tr_live_<random> or tr_test_<random>
    prefix = "tr_live_"
    random_part = secrets.token_urlsafe(32)
    full_key = f"{prefix}{random_part}"
    key_prefix = full_key[:12]  # e.g., "tr_live_abc1"
    key_hash = hash_token(full_key)
    return full_key, key_prefix, key_hash


def generate_verification_token() -> str:
    """Generate a secure random token for email verification/password reset."""
    return secrets.token_urlsafe(32)


def get_password_reset_token_expiry() -> datetime:
    """Get expiry time for password reset tokens (1 hour)."""
    return datetime.now(timezone.utc) + timedelta(hours=1)


def validate_password_strength(password: str) -> None:
    """Validate password meets minimum complexity requirements.
    
    Raises ValueError if password is too weak.
    """
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters long")
    if not any(c.isupper() for c in password):
        raise ValueError("Password must contain at least one uppercase letter")
    if not any(c.islower() for c in password):
        raise ValueError("Password must contain at least one lowercase letter")
    if not any(c.isdigit() for c in password):
        raise ValueError("Password must contain at least one digit")
    if not any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in password):
        raise ValueError("Password must contain at least one special character")
