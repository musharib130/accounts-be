from datetime import datetime, timezone
from decimal import Decimal

from app.models.transaction_line import LineType, TransactionLine

from tests.factories.base import SQLModelFactory

import uuid


class TransactionLineFactory(SQLModelFactory):
    @classmethod
    def build(cls, **overrides) -> TransactionLine:
        defaults = dict(
            id=uuid.uuid4(),
            journal_entry_id=uuid.uuid4(),
            account_id=uuid.uuid4(),
            type=LineType.DR,
            amount=Decimal("100.00"),
            created_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return TransactionLine(**defaults)
