from fastapi import APIRouter

from app.api.v1.accounts import router as accounts_router
from app.api.v1.actions import router as actions_router
from app.api.v1.auth import router as auth_router
from app.api.v1.execution import router as execution_router
from app.api.v1.health import router as health_router
from app.api.v1.journal_entries import router as journal_entries_router
from app.api.v1.logs import router as logs_router
from app.api.v1.periods import router as periods_router
from app.api.v1.permissions import router as permissions_router
from app.api.v1.reports import router as reports_router
from app.api.v1.scheduled_actions import router as scheduled_actions_router
from app.api.v1.users import router as users_router

router = APIRouter()

router.include_router(health_router)
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(accounts_router)
router.include_router(actions_router)
router.include_router(execution_router)
router.include_router(journal_entries_router)
router.include_router(logs_router)
router.include_router(periods_router)
router.include_router(permissions_router)
router.include_router(reports_router)
router.include_router(scheduled_actions_router)
