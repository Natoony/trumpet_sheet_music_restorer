"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import List, Literal, Optional

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_NAME: str = "Sheet Music Restorer"
    APP_VERSION: str = "2.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api/v1"
    SECRET_KEY: str = Field(..., min_length=32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/trumpet_restorer"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # Where jobs run: "celery" (needs Redis) or "inline" (inside the API, for development)
    JOB_RUNNER: Literal["celery", "inline"] = "celery"

    # Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"
    CELERY_TASK_TRACK_STARTED: bool = True
    CELERY_TASK_TIME_LIMIT: int = 1800  # 30 min

    # SlowAPI rate limiting
    RATELIMIT_STORAGE_URI: str = "memory://"
    RATELIMIT_STRATEGY: str = "fixed-window"

    # Storage
    STORAGE_BACKEND: str = "local"  # "local" | "s3" | "r2"
    LOCAL_STORAGE_PATH: Path = Path("./storage")
    S3_ENDPOINT_URL: Optional[str] = None
    S3_ACCESS_KEY: Optional[str] = None
    S3_SECRET_KEY: Optional[str] = None
    S3_BUCKET: str = "trumpet-restorer"
    S3_REGION: str = "us-east-1"
    FILE_TTL_HOURS: int = 24
    MAX_UPLOAD_SIZE_MB: int = 100

    # MuseScore
    MUSESCORE_PATH: Optional[str] = None
    MUSESCORE_TIMEOUT_SECONDS: int = 120

    # OMR Engines
    OEMER_ENABLED: bool = True
    AUDIVERIS_PATH: str = "audiveris"
    OMR_TIMEOUT_SECONDS: int = 300

    # Audio Processing
    CREPE_MODEL_CAPACITY: str = "tiny"  # "tiny" | "small" | "medium" | "large"
    CREPE_MODEL_PATH: Optional[str] = None
    BASIC_PITCH_ENABLED: bool = True
    AUDIO_SAMPLE_RATE: int = 16000
    AUDIO_MAX_DURATION_SECONDS: int = 300  # 5 minutes
    TEMPO_MIN_BPM: float = 40.0
    TEMPO_MAX_BPM: float = 240.0

    # Rate Limiting
    RATE_LIMIT_UPLOADS_PER_MINUTE: int = 10
    RATE_LIMIT_UPLOADS_PER_DAY_FREE: int = 20
    RATE_LIMIT_UPLOADS_PER_DAY_PRO: int = 500

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "capacitor://localhost",  # the iOS app
    ]
    CORS_ALLOW_CREDENTIALS: bool = True

    # Frontend URL (for email links, etc.)
    FRONTEND_URL: str = "http://localhost:5173"

    # Email (optional)
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    EMAIL_FROM: str = "noreply@example.com"

    # Sentry
    SENTRY_DSN: Optional[str] = None
    SENTRY_ENVIRONMENT: Optional[str] = None

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False

    @field_validator("LOCAL_STORAGE_PATH", mode="before")
    @classmethod
    def ensure_path(cls, v: str | Path) -> Path:
        path = Path(v)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @field_validator("CREPE_MODEL_CAPACITY")
    @classmethod
    def validate_crepe_capacity(cls, v: str) -> str:
        valid = {"tiny", "small", "medium", "large"}
        if v not in valid:
            raise ValueError(f"CREPE_MODEL_CAPACITY must be one of {valid}")
        return v

    @model_validator(mode="after")
    def refuse_example_key(self) -> "Settings":
        # The example key is public, so anyone could sign in as any user with it.
        if not self.DEBUG and self.SECRET_KEY.startswith("your-super-secret-key"):
            raise ValueError("SECRET_KEY is still the one from .env.example. Set your own.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
