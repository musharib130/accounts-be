import pytest

from app.models.user import UserRole
from app.services.password_service import hash_password


@pytest.mark.asyncio
async def test_register_success(async_client):
    response = await async_client.post(
        "/v1/auth/register",
        json={
            "email": "newuser@example.com",
            "username": "newuser",
            "password": "SecurePass123!",
            "full_name": "New User",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "newuser@example.com"
    assert data["username"] == "newuser"
    assert data["full_name"] == "New User"
    assert data["role"] == UserRole.STANDARD_USER.value
    assert "id" in data
    assert "hashed_password" not in data
    assert "created_at" in data


@pytest.mark.asyncio
async def test_register_duplicate_email(async_client):
    await async_client.post(
        "/v1/auth/register",
        json={
            "email": "dup@example.com",
            "username": "user1",
            "password": "SecurePass123!",
            "full_name": "User One",
        },
    )
    response = await async_client.post(
        "/v1/auth/register",
        json={
            "email": "dup@example.com",
            "username": "user2",
            "password": "SecurePass123!",
            "full_name": "User Two",
        },
    )
    assert response.status_code == 409
    data = response.json()
    assert data["code"] == "conflict"


@pytest.mark.asyncio
async def test_register_duplicate_username(async_client):
    await async_client.post(
        "/v1/auth/register",
        json={
            "email": "user1@example.com",
            "username": "dupname",
            "password": "SecurePass123!",
            "full_name": "User One",
        },
    )
    response = await async_client.post(
        "/v1/auth/register",
        json={
            "email": "user2@example.com",
            "username": "dupname",
            "password": "SecurePass123!",
            "full_name": "User Two",
        },
    )
    assert response.status_code == 409
    data = response.json()
    assert data["code"] == "conflict"


@pytest.mark.asyncio
async def test_register_invalid_email(async_client):
    response = await async_client.post(
        "/v1/auth/register",
        json={
            "email": "not-an-email",
            "username": "validuser",
            "password": "SecurePass123!",
            "full_name": "Valid User",
        },
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_register_short_password(async_client):
    response = await async_client.post(
        "/v1/auth/register",
        json={
            "email": "valid@example.com",
            "username": "validuser",
            "password": "1234567",
            "full_name": "Valid User",
        },
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_register_empty_body(async_client):
    response = await async_client.post("/v1/auth/register", json={})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_success(async_client):
    await async_client.post(
        "/v1/auth/register",
        json={
            "email": "loginuser@example.com",
            "username": "loginuser",
            "password": "SecurePass123!",
            "full_name": "Login User",
        },
    )
    response = await async_client.post(
        "/v1/auth/login",
        json={"username": "loginuser", "password": "SecurePass123!"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(async_client):
    await async_client.post(
        "/v1/auth/register",
        json={
            "email": "wrongpw@example.com",
            "username": "wrongpw",
            "password": "SecurePass123!",
            "full_name": "Wrong PW",
        },
    )
    response = await async_client.post(
        "/v1/auth/login",
        json={"username": "wrongpw", "password": "WrongPassword!"},
    )
    assert response.status_code == 401
    data = response.json()
    assert data["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_login_nonexistent_user(async_client):
    response = await async_client.post(
        "/v1/auth/login",
        json={"username": "nobody", "password": "irrelevant"},
    )
    assert response.status_code == 401
    data = response.json()
    assert data["code"] == "unauthorized"


@pytest.mark.asyncio
async def test_login_inactive_user(async_client, override_get_db):
    from app.api.deps import get_db
    from app.main import app

    # Register user
    await async_client.post(
        "/v1/auth/register",
        json={
            "email": "inactive@example.com",
            "username": "inactive",
            "password": "SecurePass123!",
            "full_name": "Inactive User",
        },
    )
    # Manually deactivate via DB
    from app.models.user import User
    from sqlmodel import Session, select

    db = next(override_get_db())
    user = db.exec(select(User).where(User.username == "inactive")).first()
    user.is_active = False
    db.add(user)
    db.commit()

    response = await async_client.post(
        "/v1/auth/login",
        json={"username": "inactive", "password": "SecurePass123!"},
    )
    assert response.status_code == 403
    data = response.json()
    assert data["code"] == "forbidden"


@pytest.mark.asyncio
async def test_refresh_success(async_client):
    await async_client.post(
        "/v1/auth/register",
        json={
            "email": "refreshuser@example.com",
            "username": "refreshuser",
            "password": "SecurePass123!",
            "full_name": "Refresh User",
        },
    )
    login_resp = await async_client.post(
        "/v1/auth/login",
        json={"username": "refreshuser", "password": "SecurePass123!"},
    )
    refresh_token = login_resp.json()["refresh_token"]

    response = await async_client.post(
        "/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"
    # Ensure we got a new refresh token
    assert data["refresh_token"] != refresh_token


@pytest.mark.asyncio
async def test_refresh_invalid_token(async_client):
    response = await async_client.post(
        "/v1/auth/refresh",
        json={"refresh_token": "not-a-valid-jwt"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_with_access_token(async_client):
    await async_client.post(
        "/v1/auth/register",
        json={
            "email": "accesstoken@example.com",
            "username": "accesstoken",
            "password": "SecurePass123!",
            "full_name": "Access Token User",
        },
    )
    login_resp = await async_client.post(
        "/v1/auth/login",
        json={"username": "accesstoken", "password": "SecurePass123!"},
    )
    access_token = login_resp.json()["access_token"]

    response = await async_client.post(
        "/v1/auth/refresh",
        json={"refresh_token": access_token},
    )
    assert response.status_code == 401
