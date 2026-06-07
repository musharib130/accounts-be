import uuid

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
        {"type": "DR", "account_name": "RCash", "amount_expression": "input.amount"},
        {"type": "CR", "account_name": "RRevenue", "amount_expression": "input.amount"},
    ]
}


class TestReports:
    @pytest.mark.asyncio
    async def test_trial_balance(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "tb1")
        tokens = await _login(async_client, "admin_tb1", "AdminPass123!")
        await _create_account(async_client, tokens, "RCash", "asset")
        await _create_account(async_client, tokens, "RRevenue", "income")
        action = await _create_action(async_client, tokens, "TBTest", VALID_DEF)

        await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 100}},
            headers=_auth_header(tokens),
        )

        response = await async_client.get(
            "/v1/reports/trial-balance",
            params={"start_date": "2020-01-01T00:00:00Z", "end_date": "2099-12-31T00:00:00Z"},
            headers=_auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["rows"]) == 2
        assert data["total_dr"] == data["total_cr"]

    @pytest.mark.asyncio
    async def test_income_statement(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "is1")
        tokens = await _login(async_client, "admin_is1", "AdminPass123!")
        await _create_account(async_client, tokens, "RCash", "asset")
        await _create_account(async_client, tokens, "RRevenue", "income")
        action = await _create_action(async_client, tokens, "ISTest", VALID_DEF)

        await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 500}},
            headers=_auth_header(tokens),
        )

        response = await async_client.get(
            "/v1/reports/income-statement",
            params={"start_date": "2020-01-01T00:00:00Z", "end_date": "2099-12-31T00:00:00Z"},
            headers=_auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_income"] == "500.0000"
        assert data["net_income"] == "500.0000"

    @pytest.mark.asyncio
    async def test_balance_sheet(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "bs1")
        tokens = await _login(async_client, "admin_bs1", "AdminPass123!")
        await _create_account(async_client, tokens, "RCash", "asset")
        await _create_account(async_client, tokens, "RRevenue", "income")
        action = await _create_action(async_client, tokens, "BSTest", VALID_DEF)

        await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 1000}},
            headers=_auth_header(tokens),
        )

        response = await async_client.get(
            "/v1/reports/balance-sheet",
            params={"as_of_date": "2099-12-31T00:00:00Z"},
            headers=_auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["asset_rows"]) == 1
        assert data["total_assets"] == "1000.0000"

    @pytest.mark.asyncio
    async def test_cashflow(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "cf1")
        tokens = await _login(async_client, "admin_cf1", "AdminPass123!")
        await _create_account(async_client, tokens, "Cash Bank", "asset")
        await _create_account(async_client, tokens, "RRevenue", "income")
        action = await _create_action(async_client, tokens, "CFTest", {
            "entries": [
                {"type": "DR", "account_name": "Cash Bank", "amount_expression": "input.amount"},
                {"type": "CR", "account_name": "RRevenue", "amount_expression": "input.amount"},
            ]
        })

        await async_client.post(
            f"/v1/actions/{action['id']}/execute",
            json={"input": {"amount": 300}},
            headers=_auth_header(tokens),
        )

        response = await async_client.get(
            "/v1/reports/cashflow",
            params={"start_date": "2020-01-01T00:00:00Z", "end_date": "2099-12-31T00:00:00Z"},
            headers=_auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_inflow"] == "300.0000"
        assert data["net_change"] == "300.0000"

    @pytest.mark.asyncio
    async def test_report_csv_format(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "csv1")
        tokens = await _login(async_client, "admin_csv1", "AdminPass123!")

        response = await async_client.get(
            "/v1/reports/trial-balance",
            params={"start_date": "2020-01-01T00:00:00Z", "end_date": "2099-12-31T00:00:00Z", "format": "csv"},
            headers=_auth_header(tokens),
        )
        assert response.status_code == 200
        assert response.headers.get("content-type", "").startswith("text/csv")

    @pytest.mark.asyncio
    async def test_report_no_auth(self, async_client):
        response = await async_client.get(
            "/v1/reports/trial-balance",
            params={"start_date": "2020-01-01T00:00:00Z", "end_date": "2099-12-31T00:00:00Z"},
        )
        assert response.status_code == 401
