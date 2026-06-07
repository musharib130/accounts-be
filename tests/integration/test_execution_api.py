import pytest

from app.models.user import User, UserRole
from app.services.password_service import hash_password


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


async def _create_account(async_client, tokens, name: str, type_: str):
    r = await async_client.post(
        "/v1/accounts",
        json={"name": name, "type": type_},
        headers=await _auth_header(tokens),
    )
    assert r.status_code == 201, f"create account failed: {r.text}"
    return r.json()


async def _create_action(async_client, tokens, name: str, definition: dict):
    r = await async_client.post(
        "/v1/actions",
        json={"name": name, "definition": definition},
        headers=await _auth_header(tokens),
    )
    assert r.status_code == 201, f"create action failed: {r.text}"
    return r.json()


VALID_DEF = {
    "entries": [
        {"type": "DR", "account_name": "TestCash", "amount_expression": "input.amount"},
        {"type": "CR", "account_name": "TestRevenue", "amount_expression": "input.amount"},
    ]
}


class TestExecuteAction:
    @pytest.mark.asyncio
    async def test_execute_action_success(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "exe1")
        tokens = await _login(async_client, "admin_exe1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")
        action = await _create_action(async_client, tokens, "ExecTest", VALID_DEF)

        response = await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 100}},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["description"] == "Action: ExecTest"
        assert len(data["lines"]) == 2
        amounts = [l["amount"] for l in data["lines"]]
        assert amounts == ["100.0000", "100.0000"]

    @pytest.mark.asyncio
    async def test_execute_action_no_auth(self, async_client):
        response = await async_client.post(
            f"/v1/actions/00000000-0000-0000-0000-000000000000/execute",
            json={"input": {"amount": 100}},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_execute_action_dry_run(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "dry1")
        tokens = await _login(async_client, "admin_dry1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")
        action = await _create_action(async_client, tokens, "DryRunTest", VALID_DEF)

        response = await async_client.post(
            f"/v1/actions/{action['id']}/execute/dry-run",
            json={"input": {"amount": 50}},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["description"] == "Action: DryRunTest"

        # Verify nothing persisted
        list_resp = await async_client.get(
            "/v1/journal-entries",
            headers=await _auth_header(tokens),
        )
        assert len(list_resp.json()) == 0

    @pytest.mark.asyncio
    async def test_execute_action_imbalanced(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "imb1")
        tokens = await _login(async_client, "admin_imb1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        imbalanced_def = {
            "entries": [
                {"type": "DR", "account_name": "TestCash", "amount_expression": "input.a"},
                {"type": "CR", "account_name": "TestRevenue", "amount_expression": "input.b"},
            ]
        }
        action = await _create_action(async_client, tokens, "ImbAction", imbalanced_def)

        response = await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"a": 100, "b": 50}},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "bad_request"

    @pytest.mark.asyncio
    async def test_execute_action_archived(self, async_client, db_session):
        import uuid as uuid_lib
        admin = _create_admin_via_db(db_session, "arch1")
        tokens = await _login(async_client, "admin_arch1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")
        action = await _create_action(async_client, tokens, "ArchivedAct", VALID_DEF)

        from app.models.action import Action
        action_obj = db_session.get(Action, uuid_lib.UUID(action["id"]))
        action_obj.is_archived = True
        db_session.add(action_obj)
        db_session.commit()

        response = await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 100}},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "bad_request"

    @pytest.mark.asyncio
    async def test_execute_idempotency(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "idem1")
        tokens = await _login(async_client, "admin_idem1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")
        action = await _create_action(async_client, tokens, "IdemAction", VALID_DEF)

        resp1 = await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 75}, "idempotency_key": "key-123"},
            headers=await _auth_header(tokens),
        )
        assert resp1.status_code == 201
        je1 = resp1.json()

        resp2 = await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 75}, "idempotency_key": "key-123"},
            headers=await _auth_header(tokens),
        )
        assert resp2.status_code == 201
        je2 = resp2.json()

        assert je1["id"] == je2["id"]

    @pytest.mark.asyncio
    async def test_execute_action_multiplied_expression(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "mul1")
        tokens = await _login(async_client, "admin_mul1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        mul_def = {
            "entries": [
                {"type": "DR", "account_name": "TestCash", "amount_expression": "input.hours * 50"},
                {"type": "CR", "account_name": "TestRevenue", "amount_expression": "input.hours * 50"},
            ]
        }
        action = await _create_action(async_client, tokens, "MulExprAct", mul_def)

        response = await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"hours": 10}},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        amounts = [l["amount"] for l in data["lines"]]
        assert amounts == ["500.0000", "500.0000"]
