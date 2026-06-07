import pytest

from app.models.user import User, UserRole
from app.services.password_service import hash_password


async def _register(async_client, suffix: str):
    body = {
        "email": f"{suffix}@example.com",
        "username": suffix,
        "password": "SecurePass123!",
        "full_name": f"{suffix.title()} User",
    }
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


class TestCreateManualJournalEntry:
    @pytest.mark.asyncio
    async def test_create_manual_journal_entry_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "jeadmin1")
        tokens = await _login(async_client, "admin_jeadmin1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        response = await async_client.post(
            "/v1/journal-entries",
            json={
                "description": "Manual JE",
                "lines": [
                    {"type": "DR", "account_name": "TestCash", "amount": 150},
                    {"type": "CR", "account_name": "TestRevenue", "amount": 150},
                ],
            },
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["description"] == "Manual JE"
        assert len(data["lines"]) == 2

    @pytest.mark.asyncio
    async def test_create_manual_journal_entry_standard_user(self, async_client):
        user = await _register(async_client, "jestduser")
        tokens = await _login(async_client, "jestduser")

        response = await async_client.post(
            "/v1/journal-entries",
            json={
                "description": "Should fail",
                "lines": [
                    {"type": "DR", "account_name": "Cash", "amount": 100},
                    {"type": "CR", "account_name": "Revenue", "amount": 100},
                ],
            },
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 403


class TestReverseJournalEntry:
    @pytest.mark.asyncio
    async def test_reverse_entry_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "rev1")
        tokens = await _login(async_client, "admin_rev1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        create_resp = await async_client.post(
            "/v1/journal-entries",
            json={
                "description": "To reverse",
                "lines": [
                    {"type": "DR", "account_name": "TestCash", "amount": 200},
                    {"type": "CR", "account_name": "TestRevenue", "amount": 200},
                ],
            },
            headers=await _auth_header(tokens),
        )
        je_id = create_resp.json()["id"]

        response = await async_client.post(
            "/v1/journal-entries/reverse",
            json={"journal_entry_id": je_id, "description": "Reversal"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        assert "Reversal" in data["description"]
        assert data["reference"] == f"REV-{je_id}"
        # Lines should have inverse types
        rev_types = [l["type"] for l in data["lines"]]
        assert "DR" in rev_types
        assert "CR" in rev_types

    @pytest.mark.asyncio
    async def test_reverse_entry_standard_user(self, async_client):
        user = await _register(async_client, "revstduser")
        tokens = await _login(async_client, "revstduser")

        response = await async_client.post(
            "/v1/journal-entries/reverse",
            json={"journal_entry_id": "00000000-0000-0000-0000-000000000000", "description": "nope"},
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 403


class TestListJournalEntries:
    @pytest.mark.asyncio
    async def test_list_entries(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "jelist1")
        tokens = await _login(async_client, "admin_jelist1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        for i in range(3):
            await async_client.post(
                "/v1/journal-entries",
                json={
                    "description": f"JE_{i}",
                    "lines": [
                        {"type": "DR", "account_name": "TestCash", "amount": 10},
                        {"type": "CR", "account_name": "TestRevenue", "amount": 10},
                    ],
                },
                headers=await _auth_header(tokens),
            )

        response = await async_client.get(
            "/v1/journal-entries",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3


class TestGetJournalEntry:
    @pytest.mark.asyncio
    async def test_get_entry(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "jeget1")
        tokens = await _login(async_client, "admin_jeget1", "AdminPass123!")
        await _create_account(async_client, tokens, "TestCash", "asset")
        await _create_account(async_client, tokens, "TestRevenue", "income")

        create_resp = await async_client.post(
            "/v1/journal-entries",
            json={
                "description": "Single JE",
                "lines": [
                    {"type": "DR", "account_name": "TestCash", "amount": 300},
                    {"type": "CR", "account_name": "TestRevenue", "amount": 300},
                ],
            },
            headers=await _auth_header(tokens),
        )
        je_id = create_resp.json()["id"]

        response = await async_client.get(
            f"/v1/journal-entries/{je_id}",
            headers=await _auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["description"] == "Single JE"
        assert len(data["lines"]) == 2
