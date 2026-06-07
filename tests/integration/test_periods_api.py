import pytest

from app.models.user import User, UserRole
from app.services.password_service import hash_password


async def _register(async_client, suffix: str):
    r = await async_client.post("/v1/auth/register", json={
        "email": f"{suffix}@example.com",
        "username": suffix,
        "password": "SecurePass123!",
        "full_name": f"{suffix.title()} User",
    })
    assert r.status_code in (201,)
    return r.json()


async def _login(async_client, username: str, password: str = "SecurePass123!"):
    r = await async_client.post(
        "/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert r.status_code == 200
    return r.json()


def _auth_header(tokens: dict) -> dict:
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
        headers=_auth_header(tokens),
    )
    assert r.status_code == 201
    return r.json()


async def _create_action(async_client, tokens, name: str, definition: dict):
    r = await async_client.post(
        "/v1/actions",
        json={"name": name, "definition": definition},
        headers=_auth_header(tokens),
    )
    assert r.status_code == 201
    return r.json()


VALID_DEF = {
    "entries": [
        {"type": "DR", "account_name": "PCash", "amount_expression": "input.amount"},
        {"type": "CR", "account_name": "PRevenue", "amount_expression": "input.amount"},
    ]
}


class TestPeriodsAPI:
    @pytest.mark.asyncio
    async def test_create_period_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "p1")
        tokens = await _login(async_client, "admin_p1", "AdminPass123!")
        response = await async_client.post(
            "/v1/periods",
            json={
                "name": "FY2026 Q1",
                "start_date": "2026-01-01T00:00:00Z",
                "end_date": "2026-03-31T00:00:00Z",
            },
            headers=_auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "FY2026 Q1"
        assert data["is_closed"] is False

    @pytest.mark.asyncio
    async def test_create_period_standard_user(self, async_client):
        await _register(async_client, "p_std")
        tokens = await _login(async_client, "p_std")
        response = await async_client.post(
            "/v1/periods",
            json={
                "name": "FY2026 Q1",
                "start_date": "2026-01-01T00:00:00Z",
                "end_date": "2026-03-31T00:00:00Z",
            },
            headers=_auth_header(tokens),
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_list_periods(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "p2")
        tokens = await _login(async_client, "admin_p2", "AdminPass123!")
        for i in range(2):
            await async_client.post(
                "/v1/periods",
                json={
                    "name": f"Period {i}",
                    "start_date": f"202{i+1}-01-01T00:00:00Z",
                    "end_date": f"202{i+1}-12-31T00:00:00Z",
                },
                headers=_auth_header(tokens),
            )

        response = await async_client.get(
            "/v1/periods",
            headers=_auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 2

    @pytest.mark.asyncio
    async def test_close_period_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "p3")
        tokens = await _login(async_client, "admin_p3", "AdminPass123!")
        await _create_account(async_client, tokens, "PCash", "asset")
        await _create_account(async_client, tokens, "PRevenue", "income")

        period_resp = await async_client.post(
            "/v1/periods",
            json={
                "name": "CloseMe",
                "start_date": "2020-01-01T00:00:00Z",
                "end_date": "2099-12-31T00:00:00Z",
            },
            headers=_auth_header(tokens),
        )
        period_id = period_resp.json()["id"]

        action = await _create_action(async_client, tokens, "PeriodAction", VALID_DEF)
        await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 500}},
            headers=_auth_header(tokens),
        )

        response = await async_client.post(
            f"/v1/periods/{period_id}/close",
            headers=_auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["period"]["is_closed"] is True
        assert "closing_entry_id" in data

    @pytest.mark.asyncio
    async def test_close_period_lock_enforcement(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "p4")
        tokens = await _login(async_client, "admin_p4", "AdminPass123!")
        await _create_account(async_client, tokens, "PCash", "asset")
        await _create_account(async_client, tokens, "PRevenue", "income")

        period_resp = await async_client.post(
            "/v1/periods",
            json={
                "name": "LockTest",
                "start_date": "2020-01-01T00:00:00Z",
                "end_date": "2099-12-31T00:00:00Z",
            },
            headers=_auth_header(tokens),
        )
        period_id = period_resp.json()["id"]

        action = await _create_action(async_client, tokens, "LockAction", VALID_DEF)
        await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 100}},
            headers=_auth_header(tokens),
        )

        await async_client.post(
            f"/v1/periods/{period_id}/close",
            headers=_auth_header(tokens),
        )

        response = await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 200}},
            headers=_auth_header(tokens),
        )
        assert response.status_code == 400
        data = response.json()
        assert "closed period" in data["detail"].lower()

    @pytest.mark.asyncio
    async def test_reopen_period_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "p5")
        tokens = await _login(async_client, "admin_p5", "AdminPass123!")

        period_resp = await async_client.post(
            "/v1/periods",
            json={
                "name": "ReopenMe",
                "start_date": "2020-01-01T00:00:00Z",
                "end_date": "2020-03-31T00:00:00Z",
            },
            headers=_auth_header(tokens),
        )
        period_id = period_resp.json()["id"]

        await async_client.post(
            f"/v1/periods/{period_id}/close",
            headers=_auth_header(tokens),
        )

        response = await async_client.post(
            f"/v1/periods/{period_id}/reopen",
            headers=_auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_closed"] is False
