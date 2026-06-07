import pytest
from pydantic import ValidationError

from app.schemas.action import ActionDefinition, EntryDefinition


def _entry(type_: str, account_name: str = "Cash", amount_expression: str = "100.00") -> dict:
    return {"type": type_, "account_name": account_name, "amount_expression": amount_expression}


class TestEntryDefinition:
    def test_valid_amount_literal(self):
        entry = EntryDefinition(type="DR", account_name="Cash", amount_expression="100.00")
        assert entry.amount_expression == "100.00"

    def test_valid_amount_input_var(self):
        entry = EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount")
        assert entry.amount_expression == "input.amount"

    def test_valid_amount_multiplied(self):
        entry = EntryDefinition(
            type="DR", account_name="Cash", amount_expression="input.hours * 50"
        )
        assert entry.amount_expression == "input.hours * 50"

    def test_valid_amount_multiplied_decimal(self):
        entry = EntryDefinition(
            type="DR", account_name="Cash", amount_expression="input.rate * 1.5"
        )
        assert entry.amount_expression == "input.rate * 1.5"

    def test_invalid_amount_garbage(self):
        with pytest.raises(ValidationError):
            EntryDefinition(type="DR", account_name="Cash", amount_expression="not-valid!")

    def test_invalid_amount_empty(self):
        with pytest.raises(ValidationError):
            EntryDefinition(type="DR", account_name="Cash", amount_expression="")

    def test_invalid_type(self):
        with pytest.raises(ValidationError):
            EntryDefinition(type="WRONG", account_name="Cash", amount_expression="100.00")


class TestActionDefinition:
    def test_valid_definition_two_entries(self):
        entries = [_entry("DR"), _entry("CR")]
        defn = ActionDefinition(entries=entries)
        assert len(defn.entries) == 2

    def test_valid_definition_multiple_entries(self):
        entries = [
            _entry("DR", "Cash"),
            _entry("DR", "Receivables"),
            _entry("CR", "Revenue"),
            _entry("CR", "Liability"),
        ]
        defn = ActionDefinition(entries=entries)
        assert len(defn.entries) == 4

    def test_invalid_missing_entries(self):
        with pytest.raises(ValidationError):
            ActionDefinition(entries=[])

    def test_invalid_single_entry(self):
        with pytest.raises(ValidationError):
            ActionDefinition(entries=[_entry("DR")])

    def test_invalid_no_dr(self):
        with pytest.raises(ValidationError):
            ActionDefinition(entries=[_entry("CR", "Revenue"), _entry("CR", "Liability")])

    def test_invalid_no_cr(self):
        with pytest.raises(ValidationError):
            ActionDefinition(entries=[_entry("DR", "Cash"), _entry("DR", "Receivables")])

    def test_invalid_duplicate_dr_account(self):
        with pytest.raises(ValidationError):
            ActionDefinition(
                entries=[
                    _entry("DR", "Cash"),
                    _entry("DR", "Cash"),
                    _entry("CR", "Revenue"),
                ]
            )

    def test_invalid_duplicate_cr_account(self):
        with pytest.raises(ValidationError):
            ActionDefinition(
                entries=[
                    _entry("DR", "Cash"),
                    _entry("CR", "Revenue"),
                    _entry("CR", "Revenue"),
                ]
            )
