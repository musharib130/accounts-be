import uuid as uuid_lib

import pytest

from app.models.user import User, UserRole
from app.services.password_service import hash_password


# ---------------------------------------------------------------------------
# Helpers (same pattern as prior phases)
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
    assert r.status_code in (201,), f"register failed: {r.text}"
    return r.json()


async def _login(async_client, username: str, password: str = "SecurePass123!"):
    r = await async_client.post(
        "/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert r.status_code == 200
    return r.json()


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


async def _create_account(async_client, tokens, name: str, type_: str, parent_id=None):
    body = {"name": name, "type": type_}
    if parent_id:
        body["parent_id"] = str(parent_id)
    r = await async_client.post("/v1/accounts", json=body, headers=await _auth_header(tokens))
    assert r.status_code == 201, f"create account failed: {r.text}"
    return r.json()


VALID_DEF = {
    "entries": [
        {"type": "DR", "account_name": "TestCash", "amount_expression": "input.amount"},
        {"type": "CR", "account_name": "TestRevenue", "amount_expression": "input.amount"},
    ]
}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class TestCreateAction:
    @pytest.mark.asyncio
    async def test_create_action_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "actadmin1")
        tokens = await _login(async_client, "admin_actadmin1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        response = await async_client.post(
            "/v1/actions",
            json={"name": "TestAction", "definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "TestAction"
        assert data["is_archived"] is False
        assert data["active_version_id"] is not None
        assert len(data["versions"]) == 1
        assert data["versions"][0]["version_number"] == 1
        assert data["versions"][0]["is_active"] is True

    @pytest.mark.asyncio
    async def test_create_action_standard_user(self, async_client):
        user = await _register(async_client, "stdact1")
        tokens = await _login(async_client, "stdact1")

        response = await async_client.post(
            "/v1/actions",
            json={"name": "ShouldFail", "definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 403
        data = response.json()
        assert data["code"] == "forbidden"

    @pytest.mark.asyncio
    async def test_create_action_no_auth(self, async_client):
        response = await async_client.post(
            "/v1/actions",
            json={"name": "NoAuth", "definition": VALID_DEF},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_create_action_duplicate_name(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "dupact1")
        tokens = await _login(async_client, "admin_dupact1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        await async_client.post(
            "/v1/actions",
            json={"name": "UniqueAction", "definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        response = await async_client.post(
            "/v1/actions",
            json={"name": "UniqueAction", "definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 409
        data = response.json()
        assert data["code"] == "conflict"

    @pytest.mark.asyncio
    async def test_create_action_invalid_definition(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "invdef1")
        tokens = await _login(async_client, "admin_invdef1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        bad_def = {
            "entries": [
                {"type": "DR", "account_name": "TestCash", "amount_expression": "input.amount"},
            ]
        }
        response = await async_client.post(
            "/v1/actions",
            json={"name": "BadDef", "definition": bad_def},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_action_nonexistent_account(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "bogusacct")
        tokens = await _login(async_client, "admin_bogusacct", "AdminPass123!")

        bad_def = {
            "entries": [
                {"type": "DR", "account_name": "BogusAccount", "amount_expression": "input.amount"},
                {"type": "CR", "account_name": "TestRevenue", "amount_expression": "input.amount"},
            ]
        }
        response = await async_client.post(
            "/v1/actions",
            json={"name": "BogusDef", "definition": bad_def},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 422


class TestListActions:
    @pytest.mark.asyncio
    async def test_list_actions(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "listact1")
        tokens = await _login(async_client, "admin_listact1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        for i in range(3):
            await async_client.post(
                "/v1/actions",
                json={"name": f"ListAction_{i}", "definition": VALID_DEF},
                headers=await _auth_header(tokens),
            )

        response = await async_client.get(
            "/v1/actions",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3


class TestGetAction:
    @pytest.mark.asyncio
    async def test_get_action_with_versions(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "getact1")
        tokens = await _login(async_client, "admin_getact1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        resp = await async_client.post(
            "/v1/actions",
            json={"name": "GetActVersions", "definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        action_id = resp.json()["id"]

        # Create v2
        await async_client.post(
            f"/v1/actions/{action_id}/versions",
            json={"definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )

        response = await async_client.get(
            f"/v1/actions/{action_id}",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["versions"]) == 2
        assert data["active_version_id"] is not None

    @pytest.mark.asyncio
    async def test_get_action_not_found(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "get404act")
        tokens = await _login(async_client, "admin_get404act", "AdminPass123!")

        response = await async_client.get(
            f"/v1/actions/{uuid_lib.uuid4()}",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 404


class TestCreateVersion:
    @pytest.mark.asyncio
    async def test_create_version_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "veradmin1")
        tokens = await _login(async_client, "admin_veradmin1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        resp = await async_client.post(
            "/v1/actions",
            json={"name": "VersionAction", "definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        action_id = resp.json()["id"]

        response = await async_client.post(
            f"/v1/actions/{action_id}/versions",
            json={"definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["version_number"] == 2
        assert data["is_active"] is True
        assert data["action_id"] == action_id

    @pytest.mark.asyncio
    async def test_create_version_standard_user(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "verstd1")
        admin_tokens = await _login(async_client, "admin_verstd1", "AdminPass123!")
        await _create_account(async_client, admin_tokens, "TestCash", "asset")
        await _create_account(async_client, admin_tokens, "TestRevenue", "income")

        resp = await async_client.post(
            "/v1/actions",
            json={"name": "StdVerAction", "definition": VALID_DEF},
            headers=await _auth_header(admin_tokens),
        )
        action_id = resp.json()["id"]

        user = await _register(async_client, "stdveruser")
        user_tokens = await _login(async_client, "stdveruser")

        response = await async_client.post(
            f"/v1/actions/{action_id}/versions",
            json={"definition": VALID_DEF},
            headers=await _auth_header(user_tokens),
        )
        assert response.status_code == 403


class TestGetActiveVersion:
    @pytest.mark.asyncio
    async def test_get_active_version(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "actv1")
        tokens = await _login(async_client, "admin_actv1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        resp = await async_client.post(
            "/v1/actions",
            json={"name": "ActiveVerTest", "definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        action_id = resp.json()["id"]

        response = await async_client.get(
            f"/v1/actions/{action_id}/versions/active",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["version_number"] == 1
        assert data["is_active"] is True


class TestActivateVersion:
    @pytest.mark.asyncio
    async def test_activate_version_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "activate1")
        tokens = await _login(async_client, "admin_activate1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        resp = await async_client.post(
            "/v1/actions",
            json={"name": "ActivateAction", "definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        action_id = resp.json()["id"]
        v1_id = resp.json()["active_version_id"]

        # Create v2 (becomes active)
        resp2 = await async_client.post(
            f"/v1/actions/{action_id}/versions",
            json={"definition": VALID_DEF},
            headers=await _auth_header(tokens),
        )
        v2_id = resp2.json()["id"]

        # Activate v1 again
        response = await async_client.patch(
            f"/v1/actions/{action_id}/versions/{v1_id}/activate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == v1_id
        assert data["is_active"] is True

        # Verify v2 is now inactive
        active_resp = await async_client.get(
            f"/v1/actions/{action_id}/versions/active",
            headers=await _auth_header(tokens),
        )
        assert active_resp.json()["id"] == v1_id

    @pytest.mark.asyncio
    async def test_activate_version_standard_user(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "actstd1")
        admin_tokens = await _login(async_client, "admin_actstd1", "AdminPass123!")
        await _create_account(async_client, admin_tokens, "TestCash", "asset")
        await _create_account(async_client, admin_tokens, "TestRevenue", "income")

        resp = await async_client.post(
            "/v1/actions",
            json={"name": "StdActAction", "definition": VALID_DEF},
            headers=await _auth_header(admin_tokens),
        )
        action_id = resp.json()["id"]
        v1_id = resp.json()["active_version_id"]

        user = await _register(async_client, "stdactivate1")
        user_tokens = await _login(async_client, "stdactivate1")

        response = await async_client.patch(
            f"/v1/actions/{action_id}/versions/{v1_id}/activate",
            headers=await _auth_header(user_tokens),
        )
        assert response.status_code == 403
