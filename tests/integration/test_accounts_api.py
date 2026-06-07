import uuid as uuid_lib

import pytest

from app.models.user import User, UserRole
from app.services.password_service import hash_password


# ---------------------------------------------------------------------------
# Helpers (same pattern as test_users_api.py)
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


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class TestCreateAccount:
    @pytest.mark.asyncio
    async def test_create_account_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "createadmin")
        tokens = await _login(async_client, "admin_createadmin", "AdminPass123!")

        response = await async_client.post(
            "/v1/accounts",
            json={"name": "Cash", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Cash"
        assert data["type"] == "asset"
        assert data["is_active"] is True
        assert "id" in data
        assert "children" in data
        assert data["children"] == []

    @pytest.mark.asyncio
    async def test_create_account_standard_user(self, async_client):
        user = await _register(async_client, "stdcreate")
        tokens = await _login(async_client, "stdcreate")

        response = await async_client.post(
            "/v1/accounts",
            json={"name": "ShouldFail", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 403
        data = response.json()
        assert data["code"] == "forbidden"

    @pytest.mark.asyncio
    async def test_create_account_no_auth(self, async_client):
        response = await async_client.post(
            "/v1/accounts",
            json={"name": "NoAuth", "type": "asset"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_create_account_duplicate_name(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "dupadmin")
        tokens = await _login(async_client, "admin_dupadmin", "AdminPass123!")

        await async_client.post(
            "/v1/accounts",
            json={"name": "UniqueName", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        response = await async_client.post(
            "/v1/accounts",
            json={"name": "UniqueName", "type": "liability"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 409
        data = response.json()
        assert data["code"] == "conflict"

    @pytest.mark.asyncio
    async def test_create_account_invalid_type(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "invtype")
        tokens = await _login(async_client, "admin_invtype", "AdminPass123!")

        response = await async_client.post(
            "/v1/accounts",
            json={"name": "Invalid", "type": "invalid"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_account_valid_parent(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "parentadmin")
        tokens = await _login(async_client, "admin_parentadmin", "AdminPass123!")

        resp1 = await async_client.post(
            "/v1/accounts",
            json={"name": "ParentAcct", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        parent_id = resp1.json()["id"]

        response = await async_client.post(
            "/v1/accounts",
            json={"name": "ChildAcct", "type": "asset", "parent_id": parent_id},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["parent_id"] == parent_id

    @pytest.mark.asyncio
    async def test_create_account_nonexistent_parent(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "badparent")
        tokens = await _login(async_client, "admin_badparent", "AdminPass123!")

        response = await async_client.post(
            "/v1/accounts",
            json={"name": "Orphan", "type": "asset", "parent_id": str(uuid_lib.uuid4())},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 404


class TestListAccounts:
    @pytest.mark.asyncio
    async def test_list_accounts(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "listadmin")
        tokens = await _login(async_client, "admin_listadmin", "AdminPass123!")

        await async_client.post(
            "/v1/accounts",
            json={"name": "AccountA", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        await async_client.post(
            "/v1/accounts",
            json={"name": "AccountB", "type": "liability"},
            headers=await _auth_header(tokens),
        )
        await async_client.post(
            "/v1/accounts",
            json={"name": "AccountC", "type": "equity"},
            headers=await _auth_header(tokens),
        )

        response = await async_client.get(
            "/v1/accounts",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3

    @pytest.mark.asyncio
    async def test_list_accounts_filter_by_type(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "filteradmin")
        tokens = await _login(async_client, "admin_filteradmin", "AdminPass123!")

        await async_client.post(
            "/v1/accounts",
            json={"name": "Cash", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        await async_client.post(
            "/v1/accounts",
            json={"name": "Revenue", "type": "income"},
            headers=await _auth_header(tokens),
        )

        response = await async_client.get(
            "/v1/accounts?type=asset",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == "Cash"

    @pytest.mark.asyncio
    async def test_list_accounts_excludes_inactive(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "inactivelist")
        tokens = await _login(async_client, "admin_inactivelist", "AdminPass123!")

        resp = await async_client.post(
            "/v1/accounts",
            json={"name": "ActiveOnly", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        acct_id = resp.json()["id"]

        await async_client.patch(
            f"/v1/accounts/{acct_id}/deactivate",
            headers=await _auth_header(tokens),
        )

        response = await async_client.get(
            "/v1/accounts",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 0

    @pytest.mark.asyncio
    async def test_list_accounts_include_inactive(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "includelist")
        tokens = await _login(async_client, "admin_includelist", "AdminPass123!")

        resp = await async_client.post(
            "/v1/accounts",
            json={"name": "IncludeMe", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        acct_id = resp.json()["id"]
        await async_client.patch(
            f"/v1/accounts/{acct_id}/deactivate",
            headers=await _auth_header(tokens),
        )

        response = await async_client.get(
            "/v1/accounts?include_inactive=true",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1


class TestGetAccount:
    @pytest.mark.asyncio
    async def test_get_account_with_children(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "getchildren")
        tokens = await _login(async_client, "admin_getchildren", "AdminPass123!")

        resp_parent = await async_client.post(
            "/v1/accounts",
            json={"name": "Parent", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        parent_id = resp_parent.json()["id"]

        await async_client.post(
            "/v1/accounts",
            json={"name": "Child1", "type": "asset", "parent_id": parent_id},
            headers=await _auth_header(tokens),
        )
        await async_client.post(
            "/v1/accounts",
            json={"name": "Child2", "type": "asset", "parent_id": parent_id},
            headers=await _auth_header(tokens),
        )

        response = await async_client.get(
            f"/v1/accounts/{parent_id}",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["children"]) == 2
        child_names = [c["name"] for c in data["children"]]
        assert "Child1" in child_names
        assert "Child2" in child_names

    @pytest.mark.asyncio
    async def test_get_account_not_found(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "get404")
        tokens = await _login(async_client, "admin_get404", "AdminPass123!")

        response = await async_client.get(
            f"/v1/accounts/{uuid_lib.uuid4()}",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 404


class TestUpdateAccount:
    @pytest.mark.asyncio
    async def test_update_account_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "updateadmin")
        tokens = await _login(async_client, "admin_updateadmin", "AdminPass123!")

        resp = await async_client.post(
            "/v1/accounts",
            json={"name": "OldName", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        acct_id = resp.json()["id"]

        response = await async_client.patch(
            f"/v1/accounts/{acct_id}",
            json={"name": "NewName"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "NewName"

    @pytest.mark.asyncio
    async def test_update_account_standard_user(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "updateguard")
        admin_tokens = await _login(async_client, "admin_updateguard", "AdminPass123!")

        resp = await async_client.post(
            "/v1/accounts",
            json={"name": "Guarded", "type": "asset"},
            headers=await _auth_header(admin_tokens),
        )
        acct_id = resp.json()["id"]

        user = await _register(async_client, "stdupdate")
        user_tokens = await _login(async_client, "stdupdate")

        response = await async_client.patch(
            f"/v1/accounts/{acct_id}",
            json={"name": "Hack"},
            headers=await _auth_header(user_tokens),
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_update_account_duplicate_name(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "dupupdate")
        tokens = await _login(async_client, "admin_dupupdate", "AdminPass123!")

        await async_client.post(
            "/v1/accounts",
            json={"name": "Original", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        resp = await async_client.post(
            "/v1/accounts",
            json={"name": "Duplicator", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        acct_id = resp.json()["id"]

        response = await async_client.patch(
            f"/v1/accounts/{acct_id}",
            json={"name": "Original"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_update_account_circular_parent(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "cycleadmin")
        tokens = await _login(async_client, "admin_cycleadmin", "AdminPass123!")

        resp_a = await async_client.post(
            "/v1/accounts",
            json={"name": "CycleA", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        resp_b = await async_client.post(
            "/v1/accounts",
            json={"name": "CycleB", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        a_id = resp_a.json()["id"]
        b_id = resp_b.json()["id"]

        await async_client.patch(
            f"/v1/accounts/{b_id}",
            json={"parent_id": str(a_id)},
            headers=await _auth_header(tokens),
        )

        response = await async_client.patch(
            f"/v1/accounts/{a_id}",
            json={"parent_id": str(b_id)},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "bad_request"


class TestDeactivateAccount:
    @pytest.mark.asyncio
    async def test_deactivate_account_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "deactadmin")
        tokens = await _login(async_client, "admin_deactadmin", "AdminPass123!")

        resp = await async_client.post(
            "/v1/accounts",
            json={"name": "ToDeactivate", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        acct_id = resp.json()["id"]

        response = await async_client.patch(
            f"/v1/accounts/{acct_id}/deactivate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_active"] is False

    @pytest.mark.asyncio
    async def test_deactivate_already_inactive(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "doubledeact")
        tokens = await _login(async_client, "admin_doubledeact", "AdminPass123!")

        resp = await async_client.post(
            "/v1/accounts",
            json={"name": "DoubleDeact", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        acct_id = resp.json()["id"]

        await async_client.patch(
            f"/v1/accounts/{acct_id}/deactivate",
            headers=await _auth_header(tokens),
        )
        response = await async_client.patch(
            f"/v1/accounts/{acct_id}/deactivate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "bad_request"


class TestActivateAccount:
    @pytest.mark.asyncio
    async def test_activate_account_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "reactadmin")
        tokens = await _login(async_client, "admin_reactadmin", "AdminPass123!")

        resp = await async_client.post(
            "/v1/accounts",
            json={"name": "ToReactivate", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        acct_id = resp.json()["id"]

        await async_client.patch(
            f"/v1/accounts/{acct_id}/deactivate",
            headers=await _auth_header(tokens),
        )

        response = await async_client.patch(
            f"/v1/accounts/{acct_id}/activate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_active"] is True

    @pytest.mark.asyncio
    async def test_activate_already_active(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "doubleact")
        tokens = await _login(async_client, "admin_doubleact", "AdminPass123!")

        resp = await async_client.post(
            "/v1/accounts",
            json={"name": "AlreadyActive", "type": "asset"},
            headers=await _auth_header(tokens),
        )
        acct_id = resp.json()["id"]

        response = await async_client.patch(
            f"/v1/accounts/{acct_id}/activate",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "bad_request"
