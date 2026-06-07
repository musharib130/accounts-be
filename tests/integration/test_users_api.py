import uuid

import pytest

from app.models.user import User, UserRole
from app.services.password_service import hash_password


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
async def _register(async_client, suffix: str, **overrides):
    body = {
        "email": f"{suffix}@example.com",
        "username": suffix,
        "password": "SecurePass123!",
        "full_name": f"{suffix.title()} User",
    }
    body.update(overrides)
    r = await async_client.post("/v1/auth/register", json=body)
    assert r.status_code in (201,)
    return r.json()


async def _login(async_client, username: str, password: str = "SecurePass123!"):
    r = await async_client.post(
        "/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert r.status_code == 200
    return r.json()


async def _login_admin(async_client):
    # Admin must be seeded differently; for testing, create admin via DB
    return await _login(async_client, "adminuser")


async def _auth_header(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _create_admin_via_db(db_session, suffix: str):
    admin = User(
        email=f"admin_{suffix}@example.com",
        username=f"admin_{suffix}",
        hashed_password=hash_password("AdminPass123!"),
        full_name=f"Admin {suffix}",
        role=UserRole.ADMIN,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    return admin


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class TestGetMe:
    @pytest.mark.asyncio
    async def test_get_me_authenticated(self, async_client):
        user = await _register(async_client, "getme")
        tokens = await _login(async_client, "getme")

        response = await async_client.get(
            "/v1/users/me", headers=await _auth_header(tokens)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "getme@example.com"
        assert data["username"] == "getme"
        assert data["role"] == "standard_user"
        assert data["id"] == user["id"]

    @pytest.mark.asyncio
    async def test_get_me_no_token(self, async_client):
        response = await async_client.get("/v1/users/me")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_me_expired_token(self, async_client):
        import app.services.token_service as ts
        import jwt
        from datetime import timedelta
        import pytest

        response = await async_client.get(
            "/v1/users/me",
            headers={"Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIiwicm9sZSI6InVzZXIiLCJ0eXBlIjoiYWNjZXNzIiwiZXhwIjoxfQ.test"},
        )
        assert response.status_code == 401


class TestUpdateMe:
    @pytest.mark.asyncio
    async def test_update_me_success(self, async_client):
        await _register(async_client, "updateme")
        tokens = await _login(async_client, "updateme")

        response = await async_client.patch(
            "/v1/users/me",
            json={"full_name": "Updated Name"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["full_name"] == "Updated Name"
        assert data["email"] == "updateme@example.com"

    @pytest.mark.asyncio
    async def test_update_me_duplicate_email(self, async_client):
        await _register(async_client, "usera")
        await _register(async_client, "userb")
        tokens_b = await _login(async_client, "userb")

        response = await async_client.patch(
            "/v1/users/me",
            json={"email": "usera@example.com"},
            headers=await _auth_header(tokens_b),
        )
        assert response.status_code == 409
        data = response.json()
        assert data["code"] == "conflict"

    @pytest.mark.asyncio
    async def test_update_me_no_auth(self, async_client):
        response = await async_client.patch(
            "/v1/users/me", json={"full_name": "Hacker"}
        )
        assert response.status_code == 401


class TestChangePassword:
    @pytest.mark.asyncio
    async def test_change_password_success(self, async_client):
        await _register(async_client, "changepw")
        tokens = await _login(async_client, "changepw")

        response = await async_client.patch(
            "/v1/users/me/password",
            json={"current_password": "SecurePass123!", "new_password": "NewStrongPass456!"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert "Password updated" in data["message"]

        # Verify can login with new password
        tokens2 = await _login(async_client, "changepw", "NewStrongPass456!")
        assert "access_token" in tokens2

    @pytest.mark.asyncio
    async def test_change_password_wrong_current(self, async_client):
        await _register(async_client, "wrongpwuser")
        tokens = await _login(async_client, "wrongpwuser")

        response = await async_client.patch(
            "/v1/users/me/password",
            json={"current_password": "WrongPass!", "new_password": "NewStrongPass456!"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "bad_request"

    @pytest.mark.asyncio
    async def test_change_password_short_new(self, async_client):
        await _register(async_client, "shortpwuser")
        tokens = await _login(async_client, "shortpwuser")

        response = await async_client.patch(
            "/v1/users/me/password",
            json={"current_password": "SecurePass123!", "new_password": "1234567"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 422


class TestListUsers:
    @pytest.mark.asyncio
    async def test_get_users_admin(self, async_client, db_session):
        # Create admin user directly via DB
        admin = _create_admin_via_db(db_session, "listadmin")
        # Create another user
        await _register(async_client, "listuser1")
        await _register(async_client, "listuser2")

        # Login as admin
        tokens = await _login(async_client, "admin_listadmin", "AdminPass123!")

        response = await async_client.get(
            "/v1/users",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 3
        usernames = [u["username"] for u in data]
        assert "admin_listadmin" in usernames
        assert "listuser1" in usernames

    @pytest.mark.asyncio
    async def test_get_users_standard_user(self, async_client):
        await _register(async_client, "stduser")
        tokens = await _login(async_client, "stduser")

        response = await async_client.get(
            "/v1/users",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 403
        data = response.json()
        assert data["code"] == "forbidden"

    @pytest.mark.asyncio
    async def test_get_users_no_auth(self, async_client):
        response = await async_client.get("/v1/users")
        assert response.status_code == 401


class TestDeactivateUser:
    @pytest.mark.asyncio
    async def test_deactivate_user_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "deactadmin")
        victim = await _register(async_client, "victim1")
        tokens = await _login(async_client, "admin_deactadmin", "AdminPass123!")

        response = await async_client.patch(
            f"/v1/users/{victim['id']}/deactivate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_active"] is False

    @pytest.mark.asyncio
    async def test_deactivate_self(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "selfdeact")
        tokens = await _login(async_client, "admin_selfdeact", "AdminPass123!")

        response = await async_client.patch(
            f"/v1/users/{admin.id}/deactivate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "bad_request"

    @pytest.mark.asyncio
    async def test_deactivate_user_not_found(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "notfoundadmin")
        tokens = await _login(async_client, "admin_notfoundadmin", "AdminPass123!")

        response = await async_client.patch(
            f"/v1/users/{uuid.uuid4()}/deactivate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_deactivate_non_admin(self, async_client):
        await _register(async_client, "stddeact")
        tokens = await _login(async_client, "stddeact")

        response = await async_client.patch(
            f"/v1/users/{uuid.uuid4()}/deactivate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 403
        data = response.json()
        assert data["code"] == "forbidden"


class TestReactivateUser:
    @pytest.mark.asyncio
    async def test_reactivate_user_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "reactadmin")
        victim = await _register(async_client, "victim2")

        # Deactivate first
        tokens = await _login(async_client, "admin_reactadmin", "AdminPass123!")
        await async_client.patch(
            f"/v1/users/{victim['id']}/deactivate",
            headers=await _auth_header(tokens),
        )

        # Reactivate
        response = await async_client.patch(
            f"/v1/users/{victim['id']}/reactivate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_active"] is True

    @pytest.mark.asyncio
    async def test_reactivate_already_active(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "alreadyactive")
        victim = await _register(async_client, "victim3")
        tokens = await _login(async_client, "admin_alreadyactive", "AdminPass123!")

        response = await async_client.patch(
            f"/v1/users/{victim['id']}/reactivate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "bad_request"
