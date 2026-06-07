import pytest

from app.models.user import User, UserRole
from app.models.scheduled_action import ScheduledAction
from app.models.action_log import ActionLog
from app.services.password_service import hash_password
from app.services.scheduler_service import SYSTEM_USER_ID, tick_scheduler, create_scheduled_action
from app.schemas.scheduler import ScheduledActionCreateRequest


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
        {"type": "DR", "account_name": "SCash", "amount_expression": "input.amount"},
        {"type": "CR", "account_name": "SRevenue", "amount_expression": "input.amount"},
    ]
}


class TestSchedulerAPI:
    @pytest.mark.asyncio
    async def test_create_schedule_admin(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "sc1")
        tokens = await _login(async_client, "admin_sc1", "AdminPass123!")
        await _create_account(async_client, tokens, "SCash", "asset")
        await _create_account(async_client, tokens, "SRevenue", "income")
        action = await _create_action(async_client, tokens, "SchedCreate", VALID_DEF)

        response = await async_client.post(
            "/v1/scheduled-actions",
            json={
                "action_id": action["id"],
                "schedule_type": "cron",
                "schedule_value": "0 9 * * 1",
            },
            headers=_auth_header(tokens),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["schedule_type"] == "cron"
        assert data["is_active"] is True

    @pytest.mark.asyncio
    async def test_create_schedule_standard_user(self, async_client):
        await _register(async_client, "sc_std")
        tokens = await _login(async_client, "sc_std")
        response = await async_client.post(
            "/v1/scheduled-actions",
            json={
                "action_id": "00000000-0000-0000-0000-000000000000",
                "schedule_type": "cron",
                "schedule_value": "0 9 * * 1",
            },
            headers=_auth_header(tokens),
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_create_schedule_invalid_cron(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "sc2")
        tokens = await _login(async_client, "admin_sc2", "AdminPass123!")
        await _create_account(async_client, tokens, "SCash", "asset")
        await _create_account(async_client, tokens, "SRevenue", "income")
        action = await _create_action(async_client, tokens, "BadCronAct", VALID_DEF)

        response = await async_client.post(
            "/v1/scheduled-actions",
            json={
                "action_id": action["id"],
                "schedule_type": "cron",
                "schedule_value": "bad cron",
            },
            headers=_auth_header(tokens),
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_list_schedules(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "sc3")
        tokens = await _login(async_client, "admin_sc3", "AdminPass123!")
        await _create_account(async_client, tokens, "SCash", "asset")
        await _create_account(async_client, tokens, "SRevenue", "income")
        action = await _create_action(async_client, tokens, "ListSched", VALID_DEF)

        for i in range(3):
            await async_client.post(
                "/v1/scheduled-actions",
                json={
                    "action_id": action["id"],
                    "schedule_type": "cron",
                    "schedule_value": f"0 {i} * * *",
                },
                headers=_auth_header(tokens),
            )

        response = await async_client.get(
            "/v1/scheduled-actions",
            headers=_auth_header(tokens),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3

    @pytest.mark.asyncio
    async def test_activate_deactivate(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "sc4")
        tokens = await _login(async_client, "admin_sc4", "AdminPass123!")
        await _create_account(async_client, tokens, "SCash", "asset")
        await _create_account(async_client, tokens, "SRevenue", "income")
        action = await _create_action(async_client, tokens, "ActDeact", VALID_DEF)

        resp = await async_client.post(
            "/v1/scheduled-actions",
            json={
                "action_id": action["id"],
                "schedule_type": "cron",
                "schedule_value": "0 9 * * 1",
            },
            headers=_auth_header(tokens),
        )
        sched_id = resp.json()["id"]

        deact = await async_client.patch(
            f"/v1/scheduled-actions/{sched_id}/deactivate",
            headers=_auth_header(tokens),
        )
        assert deact.json()["is_active"] is False

        act = await async_client.patch(
            f"/v1/scheduled-actions/{sched_id}/activate",
            headers=_auth_header(tokens),
        )
        assert act.json()["is_active"] is True

    @pytest.mark.asyncio
    async def test_delete_schedule(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "sc5")
        tokens = await _login(async_client, "admin_sc5", "AdminPass123!")
        await _create_account(async_client, tokens, "SCash", "asset")
        await _create_account(async_client, tokens, "SRevenue", "income")
        action = await _create_action(async_client, tokens, "DeletableAct", VALID_DEF)

        resp = await async_client.post(
            "/v1/scheduled-actions",
            json={
                "action_id": action["id"],
                "schedule_type": "cron",
                "schedule_value": "0 9 * * 1",
            },
            headers=_auth_header(tokens),
        )
        sched_id = resp.json()["id"]

        del_resp = await async_client.delete(
            f"/v1/scheduled-actions/{sched_id}",
            headers=_auth_header(tokens),
        )
        assert del_resp.status_code == 204

        get_resp = await async_client.get(
            "/v1/scheduled-actions",
            headers=_auth_header(tokens),
        )
        assert len(get_resp.json()) == 0

    @pytest.mark.asyncio
    async def test_update_schedule(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "sc6")
        tokens = await _login(async_client, "admin_sc6", "AdminPass123!")
        await _create_account(async_client, tokens, "SCash", "asset")
        await _create_account(async_client, tokens, "SRevenue", "income")
        action = await _create_action(async_client, tokens, "UpdatableAct", VALID_DEF)

        resp = await async_client.post(
            "/v1/scheduled-actions",
            json={
                "action_id": action["id"],
                "schedule_type": "cron",
                "schedule_value": "0 9 * * 1",
            },
            headers=_auth_header(tokens),
        )
        sched_id = resp.json()["id"]

        update_resp = await async_client.patch(
            f"/v1/scheduled-actions/{sched_id}",
            json={"schedule_value": "30 8 * * 1"},
            headers=_auth_header(tokens),
        )
        assert update_resp.status_code == 200
        assert update_resp.json()["schedule_value"] == "30 8 * * 1"

    @pytest.mark.asyncio
    async def test_tick_executes_due(self, async_client, db_session):
        admin = _create_admin_via_db(db_session, "sc7")
        tokens = await _login(async_client, "admin_sc7", "AdminPass123!")
        await _create_account(async_client, tokens, "SCash", "asset")
        await _create_account(async_client, tokens, "SRevenue", "income")
        action = await _create_action(async_client, tokens, "TickTestAct", VALID_DEF)

        from datetime import datetime, timezone

        from app.services.scheduler_service import SYSTEM_USER_ID
        from app.models.user import User, UserRole
        from app.services.password_service import hash_password
        existing_sys = db_session.get(User, SYSTEM_USER_ID)
        if not existing_sys:
            sys_user = User(
                id=SYSTEM_USER_ID,
                email="system@test.local",
                username="system_test",
                hashed_password=hash_password("Test123!"),
                full_name="System",
                role=UserRole.ADMIN,
            )
            db_session.add(sys_user)
            db_session.commit()

        create_scheduled_action(
            db_session,
            ScheduledActionCreateRequest(
                action_id=__import__("uuid").UUID(action["id"]),
                schedule_type="interval",
                schedule_value="1s",
                input_payload={"amount": 42},
                start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
                end_date=datetime(2099, 12, 31, tzinfo=timezone.utc),
            ),
            admin.id,
        )

        tick_scheduler(db_session)

        logs = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(ActionLog)
            .where(ActionLog.action_id == __import__("uuid").UUID(action["id"]))
        ).all()
        assert len(logs) >= 1
