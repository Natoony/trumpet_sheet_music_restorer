"""The migrations build the same tables as the models."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url, text

from app.config import settings
from tests.conftest import other_connection

BACKEND = Path(__file__).parents[1]


@pytest.fixture
def alembic(monkeypatch):
    monkeypatch.chdir(BACKEND)
    return Config("alembic.ini")


def test_migrations_start_with_a_percent_sign_in_the_password(alembic, monkeypatch, capsys):
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+asyncpg://postgres:p%40ss@localhost/x")
    command.upgrade(alembic, "head", sql=True)
    assert "CREATE TABLE users" in capsys.readouterr().out


@pytest.mark.skipif(settings.DATABASE_URL.startswith("sqlite"), reason="needs TEST_DATABASE_URL")
def test_migrations_match_the_models(alembic, monkeypatch):
    server = other_connection.execution_options(isolation_level="AUTOCOMMIT")
    with server.connect() as db:
        db.execute(text("DROP DATABASE IF EXISTS migration_check"))
        db.execute(text("CREATE DATABASE migration_check"))
    url = make_url(settings.DATABASE_URL).set(database="migration_check")
    monkeypatch.setattr(settings, "DATABASE_URL", url.render_as_string(hide_password=False))
    command.upgrade(alembic, "head")
    command.check(alembic)
    command.downgrade(alembic, "base")
    with server.connect() as db:
        db.execute(text("DROP DATABASE migration_check"))
