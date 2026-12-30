"""Authentication API routes."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import check_login_rate_limit, get_current_user, get_db, record_login_attempt
from app.config import settings
from app.models.user import User, RefreshToken, SubscriptionTier
from app.schemas.user import (
    LoginRequest,
    RegisterRequest,
    Token,
    UserResponse,
    PasswordResetRequest,
    PasswordResetConfirm,
    EmailVerificationRequest,
    APIKeyCreate,
    APIKeyCreated,
    APIKeyResponse,
)
from app.utils.auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_verification_token,
    get_password_reset_token_expiry,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.utils.logging import get_logger

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = get_logger(__name__)

security = HTTPBearer(auto_error=False)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    data: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Register a new user."""
    # Check if email exists
    existing = await db.execute(select(User).where(User.email == data.email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    # Validate password strength
    try:
        validate_password_strength(data.password)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )

    user = User(
        email=data.email,
        hashed_password=hash_password(data.password),
        full_name=data.full_name,
        tier=SubscriptionTier.FREE,
        is_verified=False,
        email_verification_token=generate_verification_token(),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    # TODO: Send verification email
    logger.info("User registered", user_id=user.id, email=user.email)

    return user


@router.post("/login", response_model=Token)
async def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> Token:
    """Login with email and password."""
    client_ip = request.client.host if request.client else "unknown"
    identifier = f"login:{client_ip}:{data.email}"

    # Check rate limit / lockout
    check_login_rate_limit(identifier)

    result = await db.execute(select(User).where(User.email == data.email))
    user = result.scalar_one_or_none()

    password_valid = user is not None and verify_password(data.password, user.hashed_password)

    if not password_valid:
        record_login_attempt(identifier, success=False)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    record_login_attempt(identifier, success=True)

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Please check your email and verify your account.",
        )

    # Create tokens
    access_token, access_jti = create_access_token(user.id)
    refresh_token, refresh_jti = create_refresh_token(user.id)

    # Store refresh token
    refresh_token_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(refresh_token),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(refresh_token_record)

    # Update last login
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()

    # Set refresh token as HttpOnly cookie
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=not settings.DEBUG,
        samesite="strict",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        path="/",
    )

    logger.info("User logged in", user_id=user.id, ip=client_ip)
    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/refresh", response_model=Token)
async def refresh_token(
    response: Response,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> Token:
    """Refresh access token using refresh token (from cookie or Authorization header)."""
    # Try cookie first, then Authorization header
    refresh_token = None
    if credentials:
        refresh_token = credentials.credentials
    else:
        # Cookie would be handled by FastAPI's Cookie() parameter
        # For simplicity, we'll use the header approach
        pass

    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token required",
        )

    try:
        payload = decode_token(refresh_token)
        if payload.type != "refresh":
            raise ValueError("Invalid token type")
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )

    # Verify token exists and not revoked
    token_hash = hash_token(refresh_token)
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked_at.is_(None),
        )
    )
    token_record = result.scalar_one_or_none()

    if not token_record or token_record.expires_at < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    user = await db.get(User, payload.sub)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    # Rotate refresh token
    token_record.revoked_at = datetime.now(timezone.utc)
    new_access_token, _ = create_access_token(user.id)
    new_refresh_token, _ = create_refresh_token(user.id)

    new_refresh_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(new_refresh_token),
        expires_at=datetime.now(timezone.utc) + settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
    )
    db.add(new_refresh_record)
    await db.commit()

    response.set_cookie(
        key="refresh_token",
        value=new_refresh_token,
        httponly=True,
        secure=not settings.DEBUG,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
    )

    return Token(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout")
async def logout(
    response: Response,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Logout and revoke refresh token."""
    if credentials:
        try:
            payload = decode_token(credentials.credentials)
            if payload.type == "refresh":
                token_hash = hash_token(credentials.credentials)
                result = await db.execute(
                    select(RefreshToken).where(RefreshToken.token_hash == token_hash)
                )
                token_record = result.scalar_one_or_none()
                if token_record:
                    token_record.revoked_at = datetime.now(timezone.utc)
                    await db.commit()
        except ValueError:
            pass

    response.delete_cookie("refresh_token")
    return {"message": "Logged out successfully"}


@router.post("/verify-email")
async def verify_email(
    data: EmailVerificationRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Verify email address with token."""
    result = await db.execute(
        select(User).where(User.email_verification_token == data.token)
    )
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token",
        )

    user.is_verified = True
    user.email_verification_token = None
    await db.commit()

    logger.info("Email verified", user_id=user.id)
    return {"message": "Email verified successfully"}


@router.post("/resend-verification")
async def resend_verification(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Resend verification email."""
    if user.is_verified:
        return {"message": "Email already verified"}

    user.email_verification_token = generate_verification_token()
    await db.commit()

    # TODO: Send verification email
    logger.info("Verification email resent", user_id=user.id)
    return {"message": "Verification email sent"}


@router.post("/forgot-password")
async def forgot_password(
    data: PasswordResetRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Request password reset."""
    result = await db.execute(select(User).where(User.email == data.email))
    user = result.scalar_one_or_none()

    # Always return success to prevent email enumeration
    if user:
        user.password_reset_token = generate_verification_token()
        user.password_reset_expires = get_password_reset_token_expiry()
        await db.commit()

        # TODO: Send password reset email
        logger.info("Password reset requested", user_id=user.id)

    return {"message": "If the email exists, a reset link has been sent"}


@router.post("/reset-password")
async def reset_password(
    data: PasswordResetConfirm,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Reset password with token."""
    result = await db.execute(
        select(User).where(User.password_reset_token == data.token)
    )
    user = result.scalar_one_or_none()

    if not user or not user.password_reset_expires or user.password_reset_expires < datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )

    user.hashed_password = hash_password(data.new_password)
    user.password_reset_token = None
    user.password_reset_expires = None
    await db.commit()

    logger.info("Password reset", user_id=user.id)
    return {"message": "Password reset successfully"}


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    user: User = Depends(get_current_user),
) -> User:
    """Get current user profile."""
    return user


# API Key management
@router.post("/api-keys", response_model=APIKeyCreated, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    data: APIKeyCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIKeyCreated:
    """Create a new API key."""
    from app.utils.auth import generate_api_key

    full_key, prefix, key_hash = generate_api_key()

    expires_at = None
    if data.expires_in_days:
        expires_at = datetime.now(timezone.utc) + datetime.timedelta(days=data.expires_in_days)

    api_key = APIKey(
        user_id=user.id,
        name=data.name,
        key_hash=key_hash,
        key_prefix=prefix,
        scopes=" ".join(data.scopes),
        expires_at=expires_at,
    )
    db.add(api_key)
    await db.commit()
    await db.refresh(api_key)

    logger.info("API key created", user_id=user.id, key_id=api_key.id)

    return APIKeyCreated(
        id=api_key.id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        scopes=data.scopes,
        expires_at=api_key.expires_at,
        last_used_at=api_key.last_used_at,
        created_at=api_key.created_at,
        revoked_at=api_key.revoked_at,
        key=full_key,  # Only returned once!
    )


@router.get("/api-keys", response_model=list[APIKeyResponse])
async def list_api_keys(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[APIKeyResponse]:
    """List user's API keys."""
    result = await db.execute(
        select(APIKey).where(APIKey.user_id == user.id).order_by(APIKey.created_at.desc())
    )
    keys = result.scalars().all()

    return [
        APIKeyResponse(
            id=k.id,
            name=k.name,
            key_prefix=k.key_prefix,
            scopes=k.scopes.split(),
            expires_at=k.expires_at,
            last_used_at=k.last_used_at,
            created_at=k.created_at,
            revoked_at=k.revoked_at,
        )
        for k in keys
    ]


@router.delete("/api-keys/{key_id}")
async def revoke_api_key(
    key_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Revoke an API key."""
    api_key = await db.get(APIKey, key_id)
    if not api_key or api_key.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )

    api_key.revoked_at = datetime.now(timezone.utc)
    await db.commit()

    logger.info("API key revoked", user_id=user.id, key_id=key_id)
    return {"message": "API key revoked"}