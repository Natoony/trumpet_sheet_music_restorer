"""User profile and settings API routes."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_pro
from app.config import settings
from app.models.user import User, SubscriptionTier
from app.schemas.user import UserProfile, UserUpdate, SubscriptionInfo
from app.utils.logging import get_logger

router = APIRouter(prefix="/users", tags=["Users"])
logger = get_logger(__name__)


@router.get("/me", response_model=UserProfile)
async def get_profile(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfile:
    """Get current user profile with usage stats."""
    # Calculate usage
    from app.models.job import Job
    from sqlalchemy import func

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    result = await db.execute(
        select(func.count(Job.id)).where(
            Job.user_id == user.id,
            Job.created_at >= today_start,
        )
    )
    usage_today = result.scalar() or 0

    usage_limit = {
        SubscriptionTier.FREE: settings.RATE_LIMIT_UPLOADS_PER_DAY_FREE,
        SubscriptionTier.PRO: settings.RATE_LIMIT_UPLOADS_PER_DAY_PRO,
        SubscriptionTier.TEAM: 2000,
        SubscriptionTier.ENTERPRISE: 10000,
    }.get(user.tier, settings.RATE_LIMIT_UPLOADS_PER_DAY_FREE)

    # Count API keys
    from app.models.user import APIKey
    result = await db.execute(
        select(func.count(APIKey.id)).where(
            APIKey.user_id == user.id,
            APIKey.revoked_at.is_(None),
        )
    )
    api_keys_count = result.scalar() or 0

    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        avatar_url=user.avatar_url,
        tier=user.tier,
        is_active=user.is_active,
        is_verified=user.is_verified,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        usage_today=usage_today,
        usage_limit=usage_limit,
        subscription_expires_at=user.subscription_expires_at,
        api_keys_count=api_keys_count,
    )


@router.patch("/me", response_model=UserProfile)
async def update_profile(
    data: UserUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfile:
    """Update user profile."""
    if data.full_name is not None:
        user.full_name = data.full_name
    if data.avatar_url is not None:
        user.avatar_url = data.avatar_url

    await db.commit()
    await db.refresh(user)

    logger.info("Profile updated", user_id=user.id)
    return await get_profile(user, db)


@router.get("/me/subscription", response_model=SubscriptionInfo)
async def get_subscription(
    user: User = Depends(get_current_user),
) -> SubscriptionInfo:
    """Get current subscription info."""
    return SubscriptionInfo(
        tier=user.tier,
        stripe_customer_id=user.stripe_customer_id,
        stripe_subscription_id=user.stripe_subscription_id,
        expires_at=user.subscription_expires_at,
        cancel_at_period_end=False,  # Would come from Stripe
    )


@router.post("/me/subscription/cancel")
async def cancel_subscription(
    user: User = Depends(require_pro),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Cancel subscription (downgrade to free at period end)."""
    # TODO: Integrate with Stripe
    # For now, just mark for cancellation
    user.subscription_expires_at = datetime.now(timezone.utc) + 30 * 24 * 3600  # 30 days
    await db.commit()

    logger.info("Subscription cancelled", user_id=user.id)
    return {"message": "Subscription will be cancelled at the end of the billing period"}


@router.delete("/me")
async def delete_account(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Delete user account and all data."""
    # This is a destructive operation - in production, add confirmation
    await db.delete(user)
    await db.commit()

    logger.info("Account deleted", user_id=user.id)
    return {"message": "Account deleted successfully"}