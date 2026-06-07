from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.transaction_line import LineType


class ExecuteRequest(BaseModel):
    input: dict[str, Decimal]
    idempotency_key: Optional[str] = Field(None, max_length=255)


class DryRunRequest(BaseModel):
    input: dict[str, Decimal]


class ManualEntryItem(BaseModel):
    type: LineType
    account_name: str = Field(..., min_length=1, max_length=255)
    amount: Decimal = Field(..., gt=0, max_digits=19, decimal_places=4)


class JournalEntryCreateRequest(BaseModel):
    description: str = Field(..., min_length=1, max_length=500)
    reference: Optional[str] = Field(None, max_length=100)
    entry_date: Optional[datetime] = None
    lines: list[ManualEntryItem] = Field(..., min_length=2)


class ReverseRequest(BaseModel):
    journal_entry_id: UUID
    description: Optional[str] = Field(None, max_length=500)


class TransactionLineResponse(BaseModel):
    id: UUID
    journal_entry_id: UUID
    account_id: UUID
    type: LineType
    amount: Decimal
    created_at: datetime

    model_config = {"from_attributes": True}


class JournalEntryResponse(BaseModel):
    id: UUID
    description: str
    reference: Optional[str] = None
    entry_date: datetime
    created_by: UUID
    created_at: datetime
    lines: list[TransactionLineResponse] = []

    model_config = {"from_attributes": True}


class ActionLogResponse(BaseModel):
    id: UUID
    action_id: UUID
    action_version_id: UUID
    journal_entry_id: Optional[UUID] = None
    triggered_by: UUID
    idempotency_key: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}
