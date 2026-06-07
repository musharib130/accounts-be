import pytest

from app.models.user import User, UserRole
from app.services.password_service import hash_password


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
        {"type": "DR", "account_name": "LCash", "amount_expression": "input.amount"},
        {"type": "CR", "account_name": "LRevenue", "amount_expression": "input.amount"},
    ]
}


class TestListLogs:
    @pytest.mark.asyncio
    async def test_list_logs(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "loglist1")
        tokens = await _login(async_client, "admin_loglist1", "AdminPass123!")
        await _create_account(async_client, tokens, "LCash", "asset")
        await _create_account(async_client, tokens, "LRevenue", "income")
        action = await _create_action(async_client, tokens, "LogListTest", VALID_DEF)

        for i in range(3):
            await async_client.post(
                f"/v1/actions/{action['id']}/execute",
                json={"input": {"amount": 10}},
                headers=await _auth_header(tokens),
            )

        response = await async_client.get(
            "/v1/logs",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3
        assert data[0]["status"] == "success"

    @pytest.mark.asyncio
    async def test_list_logs_filter_by_action(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "logfilt1")
        tokens = await _login(async_client, "admin_logfilt1", "AdminPass123!")
        await _create_account(async_client, tokens, "LCash", "asset")
        await _create_account(async_client, tokens, "LRevenue", "income")

        a1 = await _create_action(async_client, tokens, "LogFiltA", VALID_DEF)
        a2 = await _create_action(async_client, tokens, "LogFiltB", VALID_DEF)

        await async_client.post(
            f"/v1/actions/{a1['id']}/execute",
            json={"input": {"amount": 10}},
            headers=await _auth_header(tokens),
        )
        await async_client.post(
            f"/v1/actions/{a2['id']}/execute",
            json={"input": {"amount": 20}},
            headers=await _auth_header(tokens),
        )

        response = await async_client.get(
            f"/v1/logs?action_id={a1['id']}",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["action_id"] == a1["id"]

    @pytest.mark.asyncio
    async def test_get_log(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "logget1")
        tokens = await _login(async_client, "admin_logget1", "AdminPass123!")
        await _create_account(async_client, tokens, "LCash", "asset")
        await _create_account(async_client, tokens, "LRevenue", "income")
        action = await _create_action(async_client, tokens, "LogGetTest", VALID_DEF)

        await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 30}},
            headers=await _auth_header(tokens),
        )

        logs_resp = await async_client.get(
            "/v1/logs",
            headers=await _auth_header(tokens),
        )
        log_id = logs_resp.json()[0]["id"]

        response = await async_client.get(
            f"/v1/logs/{log_id}",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == log_id
        assert data["status"] == "success"
