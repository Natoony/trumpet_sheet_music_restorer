"""The migrations build the same tables as the models."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, insert, make_url, select, text

from app.config import settings
from app.database import Base
from app.models import User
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


@pytest.fixture
def empty_database(monkeypatch):
    if settings.DATABASE_URL.startswith("sqlite"):
        pytest.skip("needs TEST_DATABASE_URL")
    server = other_connection.execution_options(isolation_level="AUTOCOMMIT")
    with server.connect() as db:
        db.execute(text("DROP DATABASE IF EXISTS migration_check"))
        db.execute(text("CREATE DATABASE migration_check"))
    url = make_url(settings.DATABASE_URL).set(database="migration_check")
    monkeypatch.setattr(settings, "DATABASE_URL", url.render_as_string(hide_password=False))
    engine = create_engine(url.set(drivername="postgresql+psycopg2"))
    yield engine
    engine.dispose()
    with server.connect() as db:
        db.execute(text("DROP DATABASE migration_check"))


def test_migrations_match_the_models(alembic, empty_database):
    command.upgrade(alembic, "head")
    command.check(alembic)
    command.downgrade(alembic, "base")


def test_a_database_the_app_made_keeps_its_data(alembic, empty_database):
    Base.metadata.create_all(empty_database)
    with empty_database.begin() as db:
        db.execute(insert(User).values(email="early@example.com", hashed_password="x"))
    command.upgrade(alembic, "head")
    command.check(alembic)
    with empty_database.connect() as db:
        assert db.scalar(select(User.email)) == "early@example.com"
