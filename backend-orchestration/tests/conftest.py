from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.database import Base, get_db
import src.models  # noqa: F401 - register all ORM tables
from src.main import app


@compiles(BigInteger, "sqlite")
def _compile_bigint_as_integer(_type: BigInteger, _compiler, **_kwargs) -> str:
    # SQLite only auto-generates primary keys for columns declared INTEGER.
    return "INTEGER"


@compiles(UUID, "sqlite")
def _compile_uuid_as_text(_type: UUID, _compiler, **_kwargs) -> str:
    return "CHAR(36)"


@compiles(JSONB, "sqlite")
def _compile_jsonb_as_json(_type: JSONB, _compiler, **_kwargs) -> str:
    return "JSON"


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    # Don't use the context manager: app startup creates tables on the
    # production engine. Tests own their SQLite schema via db_session.
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.clear()


@pytest.fixture
def registered_user(client: TestClient) -> tuple[dict, str]:
    response = client.post(
        "/api/auth/register",
        json={"name": "Test User", "email": "user@example.com", "password": "secure-pass-123"},
    )
    assert response.status_code == 201
    user = response.json()
    login = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "secure-pass-123"},
    )
    assert login.status_code == 200
    return user, login.json()["access_token"]


@pytest.fixture
def registered_admin(client: TestClient) -> tuple[dict, str]:
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Test Admin",
            "email": "admin@example.com",
            "password": "secure-pass-123",
            "role": "ADMIN",
        },
    )
    assert response.status_code == 201
    user = response.json()
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "secure-pass-123"},
    )
    assert login.status_code == 200
    return user, login.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
