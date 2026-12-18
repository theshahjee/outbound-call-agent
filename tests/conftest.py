"""
Shared fixtures.

Config is read from the environment at import time, so fake values are set
before any `app` module is imported. Every external boundary (Postgres,
Twilio, Vapi, S3) is replaced in the tests; nothing here touches the network.
"""
import os

os.environ.update(
    POSTGRES_USER="test",
    POSTGRES_PASSWORD="test",
    POSTGRES_DB="test",
    POSTGRES_HOST="localhost",
    POSTGRES_PORT="5432",
    TWILIO_ACCOUNT_SID="ACtest",
    TWILIO_AUTH_TOKEN="test-token",
    PHONE_NUMBER_FROM="+441000000000",
    WEBHOOK_URL="wss://test.local/calls/media-stream",
    DOMAIN="https://test.local",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.database.models import Base  # noqa: E402
from app.database.models.base import get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def db_path(tmp_path):
    """A fresh SQLite file per test with the real schema created on it."""
    path = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    engine.dispose()
    return path


@pytest.fixture
def sync_session(db_path):
    """Sync session for seeding rows and checking what the code wrote."""
    engine = create_engine(f"sqlite:///{db_path}")
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    yield Session
    engine.dispose()


@pytest.fixture
async def async_session(db_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", poolclass=NullPool)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def client(db_path):
    """
    TestClient with get_db pointed at SQLite.

    Not used as a context manager on purpose: that would run the lifespan hook,
    which connects to Postgres to create tables.
    """
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", poolclass=NullPool)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with Session() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()
