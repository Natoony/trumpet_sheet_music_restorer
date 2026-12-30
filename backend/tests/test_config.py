"""Test configuration and basic functionality."""

import pytest
from app.config import Settings


def test_settings_load():
    """Test that settings can be loaded with required values."""
    # This test will fail without proper env vars, but validates structure
    class TestSettings(Settings):
        SECRET_KEY: str = "test-secret-key-that-is-at-least-32-chars-long"
        DATABASE_URL: str = "sqlite+aiosqlite:///test.db"

    settings = TestSettings()
    assert settings.APP_NAME == "Trumpet Sheet Music Restorer"
    assert settings.ALGORITHM == "HS256"
    assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 15


def test_crepe_capacity_validation():
    """Test CREPE model capacity validation."""
    class TestSettings(Settings):
        SECRET_KEY: str = "test-secret-key-that-is-at-least-32-chars-long"
        DATABASE_URL: str = "sqlite+aiosqlite:///test.db"
        CREPE_MODEL_CAPACITY: str = "tiny"

    settings = TestSettings()
    assert settings.CREPE_MODEL_CAPACITY in {"tiny", "small", "medium", "large"}

    with pytest.raises(ValueError):
        class BadSettings(Settings):
            SECRET_KEY: str = "test-secret-key-that-is-at-least-32-chars-long"
            DATABASE_URL: str = "sqlite+aiosqlite:///test.db"
            CREPE_MODEL_CAPACITY: str = "invalid"

        BadSettings()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])