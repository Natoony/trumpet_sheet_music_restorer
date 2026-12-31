"""User and authentication schemas."""

from datetime import datetime
from typing import Annotated, Optional, List

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.models.user import SubscriptionTier


# Phones capitalise the first letter, and nobody has two addresses that differ only by case.
LowerEmail = Annotated[EmailStr, AfterValidator(str.lower)]


class UserBase(BaseModel):
    email: EmailStr
    full_name: Optional[str] = Field(default=None, max_length=255)


class UserCreate(UserBase):
    password: str = Field(..., max_length=128)  # strength is checked in utils/auth.py


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=255)
    avatar_url: Optional[str] = Field(default=None, max_length=500)


class UserResponse(UserBase):
    id: int
    tier: SubscriptionTier
    is_active: bool
    is_verified: bool
    created_at: datetime
    last_login_at: Optional[datetime]

    class Config:
        from_attributes = True


class UserProfile(UserResponse):
    """Extended profile with usage stats."""

    usage_today: int
    usage_limit: int
    subscription_expires_at: Optional[datetime]
    api_keys_count: int


class Token(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None  # only for the native app; browsers get a cookie
    token_type: str = "bearer"
    expires_in: int  # seconds


class TokenPayload(BaseModel):
    sub: int  # user_id
    exp: int
    iat: int
    type: str  # "access" | "refresh"
    jti: str  # unique token ID


class LoginRequest(BaseModel):
    email: LowerEmail
    password: str = Field(..., max_length=128)


class RegisterRequest(UserCreate):
    email: LowerEmail


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., max_length=128)


class EmailVerificationRequest(BaseModel):
    token: str


class APIKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    scopes: List[str] = Field(default=["read", "write"])
    expires_in_days: Optional[int] = Field(default=None, ge=1, le=365)


class APIKeyResponse(BaseModel):
    id: int
    name: str
    key_prefix: str
    scopes: List[str]
    expires_at: Optional[datetime]
    last_used_at: Optional[datetime]
    created_at: datetime
    revoked_at: Optional[datetime]

    class Config:
        from_attributes = True


class APIKeyCreated(APIKeyResponse):
    """Response when creating an API key (includes full key)."""

    key: str  # Only returned once!


class SubscriptionInfo(BaseModel):
    tier: SubscriptionTier
    stripe_customer_id: Optional[str]
    stripe_subscription_id: Optional[str]
    expires_at: Optional[datetime]
    cancel_at_period_end: bool