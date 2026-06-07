from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.api.deps import get_current_user, get_db, require_admin
from app.models.user import User
from app.schemas.execution import (
    JournalEntryCreateRequest,
    JournalEntryResponse,
    ReverseRequest,
    TransactionLineResponse,
)
from app.services import journal_entry_service

router = APIRouter(prefix="/journal-entries", tags=["journal-entries"])


@router.post("", response_model=JournalEntryResponse, status_code=201)
def create_journal_entry_endpoint(
    body: JournalEntryCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    je = journal_entry_service.create_manual_journal_entry(db, body, current_user.id)
    return _build_je_response(db, je)


@router.get("", response_model=list[JournalEntryResponse])
def list_journal_entries_endpoint(
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    user_id: Optional[UUID] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    entries = journal_entry_service.get_journal_entries(
        db, skip=skip, limit=limit, start_date=start_date, end_date=end_date, user_id=user_id
    )
    return [JournalEntryResponse.model_validate(e, from_attributes=True) for e in entries]


@router.get("/{journal_entry_id}", response_model=JournalEntryResponse)
def get_journal_entry_endpoint(
    journal_entry_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    je = journal_entry_service.get_journal_entry(db, journal_entry_id)
    return _build_je_response(db, je)


@router.post("/reverse", response_model=JournalEntryResponse, status_code=201)
def reverse_journal_entry_endpoint(
    body: ReverseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    je = journal_entry_service.reverse_journal_entry(db, body.journal_entry_id, body.description, current_user.id)
    return _build_je_response(db, je)


def _build_je_response(db: Session, je) -> JournalEntryResponse:
    resp = JournalEntryResponse.model_validate(je, from_attributes=True)
    lines = journal_entry_service.get_journal_entry_lines(db, je.id)
    resp.lines = [TransactionLineResponse.model_validate(l, from_attributes=True) for l in lines]
    return resp
