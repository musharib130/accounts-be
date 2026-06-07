import uuid
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum

from sqlalchemy import DECIMAL, Column, Index
from sqlmodel import Field, SQLModel


class LineType(str, Enum):
    DR = "DR"
    CR = "CR"


class TransactionLine(SQLModel, table=True):
    __tablename__ = "transaction_lines"
    __table_args__ = (
        Index("ix_txn_lines_journal_entry_id", "journal_entry_id"),
        Index("ix_txn_lines_account_id", "account_id"),
        Index("ix_txn_lines_account_created", "account_id", "created_at"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    journal_entry_id: uuid.UUID = Field(foreign_key="journal_entries.id")
    account_id: uuid.UUID = Field(foreign_key="accounts.id")
    type: LineType
    amount: Decimal = Field(sa_column=Column(DECIMAL(19, 4), nullable=False))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
