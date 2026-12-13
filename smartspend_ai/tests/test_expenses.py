"""Automated tests for Expense CRUD, validation, filtering, categories, and ingestion."""

from __future__ import annotations

import pytest

from app.database.models import IncomingTransaction
from app.services.expense_service import (
    DuplicateTransactionError,
    NotFoundError,
    TransactionSourceAdapter,
)
from app.utils.validators import ValidationError


class MockUpiAdapter(TransactionSourceAdapter):
    source_name = "upi"

    def parse(self, raw_payload: dict) -> IncomingTransaction | None:
        if raw_payload.get("type") != "debit":
            return None
        return IncomingTransaction(
            title=raw_payload["merchant"],
            amount=raw_payload["amount"],
            expense_date=raw_payload["date"],
            expense_time=raw_payload["time"],
            payment_method="UPI",
            description="Auto-parsed UPI debit",
            source="upi",
            external_ref=raw_payload["utr"],
        )


def test_add_valid_expense_and_defaults(app_ctx):
    exp_svc = app_ctx["expenses"]
    food = exp_svc.get_category_by_name("Food")
    assert food is not None

    created = exp_svc.add_expense(
        title="  Masala Dosa  ",
        amount="120.50",
        category_id=food.id,
        expense_date="2026-12-13",
        expense_time="09:15",
        payment_method="UPI",
        description="Breakfast near office",
    )
    assert created.transaction_uid.startswith("TXN-")
    assert created.title == "Masala Dosa"
    assert created.amount == 120.5
    assert created.expense_date == "2026-12-13"
    assert created.expense_time == "09:15:00"
    assert created.category_name == "Food"
    assert created.source == "manual"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"title": "", "amount": 100, "expense_date": "2026-12-13", "expense_time": "10:00"},
        {"title": "   ", "amount": 100, "expense_date": "2026-12-13", "expense_time": "10:00"},
        {"title": "Coffee", "amount": 0, "expense_date": "2026-12-13", "expense_time": "10:00"},
        {"title": "Coffee", "amount": -50, "expense_date": "2026-12-13", "expense_time": "10:00"},
        {"title": "Coffee", "amount": "abc", "expense_date": "2026-12-13", "expense_time": "10:00"},
        {"title": "Coffee", "amount": float("nan"), "expense_date": "2026-12-13", "expense_time": "10:00"},
        {"title": "Coffee", "amount": 50, "expense_date": "13-12-2026", "expense_time": "10:00"},
        {"title": "Coffee", "amount": 50, "expense_date": "2026-02-30", "expense_time": "10:00"},
        {"title": "Coffee", "amount": 50, "expense_date": "2026-12-13", "expense_time": "25:99"},
    ],
)
def test_add_invalid_expenses_raises_validation_error(app_ctx, kwargs):
    exp_svc = app_ctx["expenses"]
    food = exp_svc.get_category_by_name("Food")
    with pytest.raises(ValidationError):
        exp_svc.add_expense(category_id=food.id, **kwargs)


def test_edit_and_delete_expense(app_ctx):
    exp_svc = app_ctx["expenses"]
    food = exp_svc.get_category_by_name("Food")
    travel = exp_svc.get_category_by_name("Travel")

    created = exp_svc.add_expense(
        title="Train Ticket",
        amount=450,
        category_id=food.id,
        expense_date="2026-12-13",
        expense_time="11:00",
    )

    updated = exp_svc.update_expense(
        created.id,
        title="Express Train Ticket",
        amount=550,
        category_id=travel.id,
        payment_method="Credit Card",
    )
    assert updated.title == "Express Train Ticket"
    assert updated.amount == 550.0
    assert updated.category_id == travel.id
    assert updated.payment_method == "Credit Card"

    deleted = exp_svc.delete_expense(created.id)
    assert deleted.id == created.id
    with pytest.raises(NotFoundError):
        exp_svc.get_expense(created.id)


def test_search_filter_and_sort_expenses(app_ctx):
    exp_svc = app_ctx["expenses"]
    food = exp_svc.get_category_by_name("Food")
    shop = exp_svc.get_category_by_name("Shopping")

    exp_svc.add_expense("Coffee", 150, category_id=food.id, expense_date="2026-12-10", expense_time="08:00")
    exp_svc.add_expense("Sneakers", 3200, category_id=shop.id, expense_date="2026-12-12", expense_time="16:30")
    exp_svc.add_expense("Biryani Dinner", 420, category_id=food.id, expense_date="2026-12-13", expense_time="20:00")

    assert len(exp_svc.list_expenses(search_query="biryani")) == 1
    assert len(exp_svc.list_expenses(category_id=food.id)) == 2
    assert len(exp_svc.list_expenses(start_date="2026-12-11", end_date="2026-12-13")) == 2

    by_amt_desc = exp_svc.list_expenses(sort_by="amount_desc")
    assert [e.amount for e in by_amt_desc] == [3200.0, 420.0, 150.0]

    by_date_asc = exp_svc.list_expenses(sort_by="date_asc")
    assert [e.title for e in by_date_asc] == ["Coffee", "Sneakers", "Biryani Dinner"]


def test_duplicate_transaction_detection_and_adapter_ingestion(app_ctx):
    exp_svc = app_ctx["expenses"]
    adapter = MockUpiAdapter()

    raw = {
        "type": "debit",
        "merchant": "Swiggy Instamart",
        "amount": 389.0,
        "date": "2026-12-13",
        "time": "14:20:00",
        "utr": "UTR99887766",
    }
    ingested = exp_svc.ingest_from_adapter(adapter, raw)
    assert ingested is not None
    assert ingested.source == "upi"
    assert ingested.category_name == "Groceries"  # auto-categorized by RuleBasedCategorizer!

    # Same external_ref must be blocked as duplicate
    with pytest.raises(DuplicateTransactionError):
        exp_svc.ingest_from_adapter(adapter, raw)

    # Exact deduplication without external_ref
    exp_svc.add_expense(
        title="Metro Ride",
        amount=45,
        expense_date="2026-12-13",
        expense_time="09:30:00",
        deduplicate_exact=True,
    )
    with pytest.raises(DuplicateTransactionError):
        exp_svc.add_expense(
            title="Metro Ride",
            amount=45,
            expense_date="2026-12-13",
            expense_time="09:30:00",
            deduplicate_exact=True,
        )


def test_custom_categories_and_default_protection(app_ctx):
    exp_svc = app_ctx["expenses"]
    food = exp_svc.get_category_by_name("Food")
    with pytest.raises(ValidationError):
        exp_svc.delete_category(food.id)

    pets = exp_svc.create_category("Pets", icon="paw", color_hex="#795548")
    exp = exp_svc.add_expense("Dog Food", 850, category_id=pets.id, expense_date="2026-12-13", expense_time="10:00")
    exp_svc.update_category(pets.id, name="Pet Care")
    assert exp_svc.get_category(pets.id).name == "Pet Care"

    exp_svc.delete_category(pets.id, reassign_to_other=True)
    reassigned = exp_svc.get_expense(exp.id)
    assert reassigned.category_name == "Other"
