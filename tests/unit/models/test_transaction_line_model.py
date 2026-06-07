from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.transaction_line import LineType

from tests.factories.transaction_line_factory import TransactionLineFactory

import uuid


class TestTransactionLineModel:
    def test_transaction_line_creation(self):
        uid = uuid.uuid4()
        tl = TransactionLineFactory.build(id=uid)
        assert tl.id == uid
        assert isinstance(tl.id, uuid.UUID)

    def test_dr_type_valid(self):
        tl = TransactionLineFactory.build(type=LineType.DR)
        assert tl.type == LineType.DR

    def test_cr_type_valid(self):
        tl = TransactionLineFactory.build(type=LineType.CR)
        assert tl.type == LineType.CR

    def test_amount_is_decimal(self):
        tl = TransactionLineFactory.build(amount=Decimal("100.00"))
        assert isinstance(tl.amount, Decimal)
        assert tl.amount == Decimal("100.00")

    def test_journal_entry_id_required(self, db_session):
        with pytest.raises(IntegrityError):
            tl = TransactionLineFactory.build(journal_entry_id=None)
            db_session.add(tl)
            db_session.commit()

    def test_account_id_required(self, db_session):
        with pytest.raises(IntegrityError):
            tl = TransactionLineFactory.build(account_id=None)
            db_session.add(tl)
            db_session.commit()

    def test_amount_required(self, db_session):
        with pytest.raises(IntegrityError):
            tl = TransactionLineFactory.build(amount=None)
            db_session.add(tl)
            db_session.commit()

    def test_type_required(self, db_session):
        with pytest.raises(IntegrityError):
            tl = TransactionLineFactory.build(type=None)
            db_session.add(tl)
            db_session.commit()

    def test_amount_precision(self):
        tl = TransactionLineFactory.build(amount=Decimal("99999999999999.9999"))
        assert tl.amount == Decimal("99999999999999.9999")
