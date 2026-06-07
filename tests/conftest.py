from collections.abc import Generator
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool


# ---------------------------------------------------------------------------
# Auth fixtures — placeholder
# ---------------------------------------------------------------------------
@pytest.fixture()
def admin_auth_headers() -> dict[str, str]:
    return {"Authorization": "Bearer placeholder-admin-token"}


@pytest.fixture()
def user_auth_headers() -> dict[str, str]:
    return {"Authorization": "Bearer placeholder-user-token"}


@pytest.fixture()
def test_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(test_engine) -> Generator[Session, Any, None]:
    with Session(test_engine) as session:
        yield session


@pytest.fixture()
def override_get_db(db_session: Session):
    def _override():
        yield db_session

    return _override


@pytest.fixture()
def app(override_get_db) -> FastAPI:
    from app.api.deps import get_db
    from app.main import app

    app.dependency_overrides[get_db] = override_get_db
    return app


@pytest.fixture()
async def async_client(app: FastAPI) -> AsyncClient:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
