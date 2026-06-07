from uuid import UUID

from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.execution import DryRunRequest, ExecuteRequest, JournalEntryResponse, TransactionLineResponse
from app.services import execution_engine
from app.services.journal_entry_service import get_journal_entry_lines

router = APIRouter(prefix="/actions", tags=["execution"])


@router.post("/{action_id}/execute", response_model=JournalEntryResponse, status_code=201)
def execute_action_endpoint(
    action_id: UUID,
    body: ExecuteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    je = execution_engine.execute_action(db, action_id, body.input, current_user.id, body.idempotency_key)
    return _build_je_response(db, je)


@router.post("/{action_id}/execute/dry-run", response_model=JournalEntryResponse)
def dry_run_endpoint(
    action_id: UUID,
    body: DryRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    je = execution_engine.execute_dry_run(db, action_id, body.input, current_user.id)
    return JournalEntryResponse.model_validate(je, from_attributes=True)


def _build_je_response(db: Session, je) -> JournalEntryResponse:
    resp = JournalEntryResponse.model_validate(je, from_attributes=True)
    lines = get_journal_entry_lines(db, je.id)
    resp.lines = [TransactionLineResponse.model_validate(l, from_attributes=True) for l in lines]
    return resp
