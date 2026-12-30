"""Fixtures d'intégration FastAPI/PostgreSQL.

Ces tests ciblent une vraie base PostgreSQL. Démarrage local recommandé :

    docker compose -f docker-compose.test.yml up -d postgres-test
    TEST_DATABASE_URL=postgresql+asyncpg://lifepilot:lifepilot@localhost:55432/lifepilot_test \
      PYTHONPATH=apps/api pytest tests/integration
"""

from __future__ import annotations

import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import asyncpg
import httpx
import pytest
import pytest_asyncio
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

REPO_ROOT = Path(__file__).resolve().parents[2]
API_ROOT = REPO_ROOT / "apps" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip(
            "TEST_DATABASE_URL absent. Lancez PostgreSQL avec "
            "docker compose -f docker-compose.test.yml up -d postgres-test."
        )
    return url


@pytest_asyncio.fixture
async def new_database(test_database_url):
    """Crée des bases jetables sur l'instance PostgreSQL de test."""
    admin_url = make_url(test_database_url).set(drivername="postgresql")
    admin = await asyncpg.connect(admin_url.render_as_string(hide_password=False))

    @asynccontextmanager
    async def create_database():
        name = f"lifepilot_test_{uuid4().hex}"
        await admin.execute(f'CREATE DATABASE "{name}"')
        try:
            yield admin_url.set(database=name)
        finally:
            await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')

    try:
        yield create_database
    finally:
        await admin.close()


@pytest_asyncio.fixture
async def isolated_database(new_database):
    async with new_database() as url:
        yield url


@pytest_asyncio.fixture
async def db_engine(isolated_database):
    from app.db.migrate import migrate

    conn = await asyncpg.connect(
        isolated_database.render_as_string(hide_password=False)
    )
    try:
        await migrate(conn, REPO_ROOT / "database")
        permissions = REPO_ROOT / "database/permissions/api_runtime.sql"
        await conn.execute(permissions.read_text())
    finally:
        await conn.close()
    engine = create_async_engine(isolated_database.set(drivername="postgresql+asyncpg"))
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine) -> AsyncIterator[AsyncSession]:
    maker = async_sessionmaker(db_engine, expire_on_commit=False)
    async with maker() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_engine, tmp_path, monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL", db_engine.url.render_as_string(hide_password=False)
    )
    monkeypatch.setenv("SECRET_KEY", "fixture-integration-jwt-key-only-for-tests")
    monkeypatch.setenv("STORAGE_LOCAL_ROOT", str(tmp_path / "documents"))
    monkeypatch.setenv("STORAGE_BACKEND", "local")

    from app.core.config import get_settings

    get_settings.cache_clear()
    import app.db.session as db_session_module

    api_engine = create_async_engine(
        db_engine.url, connect_args={"server_settings": {"role": "lifepilot_api"}}
    )
    monkeypatch.setattr(db_session_module, "engine", api_engine)
    monkeypatch.setattr(
        db_session_module,
        "AsyncSessionLocal",
        async_sessionmaker(
            bind=api_engine,
            autoflush=False,
            expire_on_commit=False,
        ),
    )

    from app.main import create_app

    try:
        app = create_app()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as async_client:
            yield async_client
    finally:
        await api_engine.dispose()
        get_settings.cache_clear()
