"""Expense & category management service plus extensible transaction ingestion pipeline."""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from app.database.db_manager import DatabaseManager
from app.database.models import Category, Expense, IncomingTransaction
from app.utils.constants import CATEGORY_KEYWORDS
from app.utils.validators import (
    ValidationError,
    validate_amount,
    validate_date,
    validate_description,
    validate_payment_method,
    validate_source,
    validate_time,
    validate_title,
)

logger = logging.getLogger(__name__)


class DuplicateTransactionError(ValueError):
    """Raised when an incoming transaction duplicates an existing recorded transaction."""


class NotFoundError(LookupError):
    """Raised when a requested expense or category does not exist."""


@dataclass(frozen=True)
class ExpenseMutationEvent:
    """Describes an expense mutation for downstream budget & notification evaluation."""

    action: str  # create | update | delete
    expense: Expense
    previous_expense: Optional[Expense] = None


class TransactionSourceAdapter(ABC):
    """Abstract adapter for future automatic transaction sources (e.g., SMS, UPI)."""

    source_name: str = "manual"

    @abstractmethod
    def parse(self, raw_payload: Any) -> Optional[IncomingTransaction]:
        """Convert a raw source event into an IncomingTransaction, or None if irrelevant."""


class RuleBasedCategorizer:
    """Predicts an expense category from merchant/title keywords."""

    def __init__(self, keyword_map: Optional[dict[str, tuple[str, ...]]] = None) -> None:
        self.keyword_map = keyword_map or CATEGORY_KEYWORDS

    def suggest_category_name(self, title: str, description: str = "") -> str:
        haystack = f"{title} {description}".lower()
        best_category = "Other"
        best_score = 0
        for category_name, keywords in self.keyword_map.items():
            for kw in keywords:
                if kw in haystack and len(kw) > best_score:
                    best_score = len(kw)
                    best_category = category_name
        return best_category


class ExpenseService:
    """Handles expense CRUD, category CRUD, filtering, and transaction ingestion."""

    def __init__(
        self,
        db: DatabaseManager,
        categorizer: Optional[RuleBasedCategorizer] = None,
    ) -> None:
        self.db = db
        self.categorizer = categorizer or RuleBasedCategorizer()
        self._listeners: list[Callable[[ExpenseMutationEvent], Any]] = []

    def register_mutation_listener(
        self,
        listener: Callable[[ExpenseMutationEvent], Any],
    ) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def _notify_listeners(self, event: ExpenseMutationEvent) -> list[Any]:
        results: list[Any] = []
        for listener in self._listeners:
            res = listener(event)
            if res is not None:
                results.append(res)
        return results

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _row_to_category(row: Any) -> Category:
        return Category(
            id=int(row["id"]),
            name=str(row["name"]),
            icon=str(row["icon"]),
            color_hex=str(row["color_hex"]),
            is_default=bool(row["is_default"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    @staticmethod
    def _row_to_expense(row: Any) -> Expense:
        return Expense(
            id=int(row["id"]),
            transaction_uid=str(row["transaction_uid"]),
            title=str(row["title"]),
            amount=float(row["amount"]),
            category_id=int(row["category_id"]),
            category_name=str(row["category_name"]),
            category_icon=str(row["category_icon"]),
            category_color=str(row["category_color"]),
            expense_date=str(row["expense_date"]),
            expense_time=str(row["expense_time"]),
            payment_method=str(row["payment_method"]),
            description=str(row["description"]),
            source=str(row["source"]),
            external_ref=row["external_ref"],
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    # ------------------------------------------------------------------
    # Category Management
    # ------------------------------------------------------------------

    def list_categories(self) -> list[Category]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM categories ORDER BY is_default DESC, name ASC"
            ).fetchall()
            return [self._row_to_category(r) for r in rows]

    def get_category(self, category_id: int) -> Category:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM categories WHERE id = ?",
                (category_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"Category {category_id} not found.")
        return self._row_to_category(row)

    def get_category_by_name(self, name: str) -> Optional[Category]:
        cleaned = (name or "").strip()
        if not cleaned:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM categories WHERE LOWER(name) = LOWER(?)",
                (cleaned,),
            ).fetchone()
        return self._row_to_category(row) if row is not None else None

    def create_category(
        self,
        name: str,
        icon: str = "tag",
        color_hex: str = "#00897B",
    ) -> Category:
        cleaned_name = validate_title(name)
        cleaned_icon = (icon or "tag").strip() or "tag"
        cleaned_color = (color_hex or "#00897B").strip()
        if not cleaned_color.startswith("#") or len(cleaned_color) not in (4, 7):
            raise ValidationError("Category color must be a valid hex code like #00897B.")
        if self.get_category_by_name(cleaned_name) is not None:
            raise ValidationError(f"Category '{cleaned_name}' already exists.")

        now = self._utc_now()
        with self.db.transaction() as conn:
            cursor = conn.execute(
                """
                INSERT INTO categories (name, icon, color_hex, is_default, created_at, updated_at)
                VALUES (?, ?, ?, 0, ?, ?)
                """,
                (cleaned_name, cleaned_icon, cleaned_color, now, now),
            )
            cat_id = int(cursor.lastrowid)
        return self.get_category(cat_id)

    def update_category(
        self,
        category_id: int,
        name: Optional[str] = None,
        icon: Optional[str] = None,
        color_hex: Optional[str] = None,
    ) -> Category:
        existing = self.get_category(category_id)
        new_name = validate_title(name) if name is not None else existing.name
        new_icon = (icon or existing.icon).strip() if icon is not None else existing.icon
        new_color = (color_hex or existing.color_hex).strip() if color_hex is not None else existing.color_hex

        if not new_color.startswith("#") or len(new_color) not in (4, 7):
            raise ValidationError("Category color must be a valid hex code.")

        duplicate = self.get_category_by_name(new_name)
        if duplicate is not None and duplicate.id != category_id:
            raise ValidationError(f"Category '{new_name}' already exists.")

        now = self._utc_now()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE categories
                SET name = ?, icon = ?, color_hex = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_name, new_icon, new_color, now, category_id),
            )
        return self.get_category(category_id)

    def delete_category(self, category_id: int, reassign_to_other: bool = True) -> None:
        cat = self.get_category(category_id)
        if cat.is_default:
            raise ValidationError(f"Default category '{cat.name}' cannot be deleted.")

        other = self.get_category_by_name("Other")
        with self.db.transaction() as conn:
            if reassign_to_other and other is not None:
                conn.execute(
                    "UPDATE expenses SET category_id = ?, updated_at = ? WHERE category_id = ?",
                    (other.id, self._utc_now(), category_id),
                )
            else:
                count_row = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM expenses WHERE category_id = ?",
                    (category_id,),
                ).fetchone()
                if count_row and int(count_row["cnt"]) > 0:
                    raise ValidationError("Cannot delete a category that still has expenses.")
            conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))

    # ------------------------------------------------------------------
    # Expense CRUD & Filtering
    # ------------------------------------------------------------------

    def _resolve_category_id(
        self,
        category_id: Optional[int],
        category_name: Optional[str],
        title: str,
        description: str,
    ) -> int:
        if category_id is not None:
            self.get_category(category_id)
            return category_id
        if category_name:
            found = self.get_category_by_name(category_name)
            if found is not None:
                return found.id
            raise ValidationError(f"Category '{category_name}' does not exist.")
        suggested = self.categorizer.suggest_category_name(title, description)
        found = self.get_category_by_name(suggested) or self.get_category_by_name("Other")
        if found is None:
            raise NotFoundError("No default categories exist in database.")
        return found.id

    def add_expense(
        self,
        title: str,
        amount: float | int | str,
        category_id: Optional[int] = None,
        category_name: Optional[str] = None,
        expense_date: Optional[str] = None,
        expense_time: Optional[str] = None,
        payment_method: str = "UPI",
        description: str = "",
        source: str = "manual",
        external_ref: Optional[str] = None,
        deduplicate_exact: bool = False,
    ) -> Expense:
        """Create and persist a validated expense, then notify listeners."""
        now_local = datetime.now()
        clean_title = validate_title(title)
        clean_amount = validate_amount(amount, allow_zero=False)
        clean_date = validate_date(expense_date or now_local.date().isoformat())
        clean_time = validate_time(expense_time or now_local.strftime("%H:%M:%S"))
        clean_method = validate_payment_method(payment_method)
        clean_desc = validate_description(description)
        clean_source = validate_source(source)
        clean_ext_ref = external_ref.strip() if external_ref else None
        resolved_cat_id = self._resolve_category_id(
            category_id, category_name, clean_title, clean_desc
        )

        with self.db.transaction() as conn:
            if clean_ext_ref:
                dup = conn.execute(
                    "SELECT id FROM expenses WHERE source = ? AND external_ref = ?",
                    (clean_source, clean_ext_ref),
                ).fetchone()
                if dup is not None:
                    raise DuplicateTransactionError(
                        f"Duplicate transaction for source={clean_source}, ref={clean_ext_ref}."
                    )

            if deduplicate_exact:
                dup = conn.execute(
                    """
                    SELECT id FROM expenses
                    WHERE LOWER(title) = LOWER(?)
                      AND ABS(amount - ?) < 0.005
                      AND expense_date = ?
                      AND expense_time = ?
                    """,
                    (clean_title, clean_amount, clean_date, clean_time),
                ).fetchone()
                if dup is not None:
                    raise DuplicateTransactionError(
                        "An identical expense at the same date and time already exists."
                    )

            uid = f"TXN-{uuid.uuid4().hex[:10].upper()}"
            now_utc = self._utc_now()
            cursor = conn.execute(
                """
                INSERT INTO expenses (
                    transaction_uid, title, amount, category_id,
                    expense_date, expense_time, payment_method,
                    description, source, external_ref, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    clean_title,
                    clean_amount,
                    resolved_cat_id,
                    clean_date,
                    clean_time,
                    clean_method,
                    clean_desc,
                    clean_source,
                    clean_ext_ref,
                    now_utc,
                    now_utc,
                ),
            )
            expense_id = int(cursor.lastrowid)

        created = self.get_expense(expense_id)
        logger.info("Added expense %s (%s, %.2f)", created.transaction_uid, created.title, created.amount)
        self._notify_listeners(ExpenseMutationEvent(action="create", expense=created))
        return created

    def get_expense(self, expense_id: int) -> Expense:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT e.*, c.name AS category_name, c.icon AS category_icon, c.color_hex AS category_color
                FROM expenses e
                JOIN categories c ON c.id = e.category_id
                WHERE e.id = ?
                """,
                (expense_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"Expense {expense_id} not found.")
        return self._row_to_expense(row)

    def update_expense(
        self,
        expense_id: int,
        title: Optional[str] = None,
        amount: Optional[float | int | str] = None,
        category_id: Optional[int] = None,
        category_name: Optional[str] = None,
        expense_date: Optional[str] = None,
        expense_time: Optional[str] = None,
        payment_method: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Expense:
        """Update an existing expense and notify listeners with before/after snapshots."""
        previous = self.get_expense(expense_id)

        new_title = validate_title(title) if title is not None else previous.title
        new_amount = validate_amount(amount, allow_zero=False) if amount is not None else previous.amount
        new_date = validate_date(expense_date) if expense_date is not None else previous.expense_date
        new_time = validate_time(expense_time) if expense_time is not None else previous.expense_time
        new_method = validate_payment_method(payment_method) if payment_method is not None else previous.payment_method
        new_desc = validate_description(description) if description is not None else previous.description

        if category_id is not None or category_name is not None:
            new_cat_id = self._resolve_category_id(category_id, category_name, new_title, new_desc)
        else:
            new_cat_id = previous.category_id

        now_utc = self._utc_now()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE expenses
                SET title = ?, amount = ?, category_id = ?,
                    expense_date = ?, expense_time = ?, payment_method = ?,
                    description = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    new_title,
                    new_amount,
                    new_cat_id,
                    new_date,
                    new_time,
                    new_method,
                    new_desc,
                    now_utc,
                    expense_id,
                ),
            )

        updated = self.get_expense(expense_id)
        logger.info("Updated expense %s", updated.transaction_uid)
        self._notify_listeners(
            ExpenseMutationEvent(action="update", expense=updated, previous_expense=previous)
        )
        return updated

    def delete_expense(self, expense_id: int) -> Expense:
        """Delete an expense and return the deleted snapshot."""
        existing = self.get_expense(expense_id)
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        logger.info("Deleted expense %s", existing.transaction_uid)
        self._notify_listeners(
            ExpenseMutationEvent(action="delete", expense=existing, previous_expense=existing)
        )
        return existing

    def list_expenses(
        self,
        search_query: Optional[str] = None,
        category_id: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        sort_by: str = "date_desc",
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list[Expense]:
        """Query expenses with search, category/date filters, sorting, and pagination."""
        clauses: list[str] = []
        params: list[Any] = []

        if search_query and search_query.strip():
            term = f"%{search_query.strip().lower()}%"
            clauses.append(
                "(LOWER(e.title) LIKE ? OR LOWER(e.description) LIKE ? "
                "OR LOWER(c.name) LIKE ? OR LOWER(e.payment_method) LIKE ? "
                "OR LOWER(e.transaction_uid) LIKE ?)"
            )
            params.extend([term, term, term, term, term])

        if category_id is not None:
            clauses.append("e.category_id = ?")
            params.append(category_id)

        if start_date:
            clauses.append("e.expense_date >= ?")
            params.append(validate_date(start_date))

        if end_date:
            clauses.append("e.expense_date <= ?")
            params.append(validate_date(end_date))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        sort_map = {
            "date_desc": "e.expense_date DESC, e.expense_time DESC, e.id DESC",
            "date_asc": "e.expense_date ASC, e.expense_time ASC, e.id ASC",
            "amount_desc": "e.amount DESC, e.expense_date DESC, e.id DESC",
            "amount_asc": "e.amount ASC, e.expense_date DESC, e.id DESC",
        }
        order_sql = sort_map.get(sort_by, sort_map["date_desc"])

        limit_sql = ""
        if limit is not None:
            limit_sql = "LIMIT ? OFFSET ?"
            params.extend([int(limit), int(offset)])

        query = f"""
            SELECT e.*, c.name AS category_name, c.icon AS category_icon, c.color_hex AS category_color
            FROM expenses e
            JOIN categories c ON c.id = e.category_id
            {where_sql}
            ORDER BY {order_sql}
            {limit_sql}
        """
        with self.db.connection() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
        return [self._row_to_expense(r) for r in rows]

    # ------------------------------------------------------------------
    # Future-Ready Automated Ingestion Pipeline
    # ------------------------------------------------------------------

    def ingest_transaction(self, payload: IncomingTransaction) -> Expense:
        """Unified ingestion entry point for manual and future SMS/UPI sources."""
        return self.add_expense(
            title=payload.title,
            amount=payload.amount,
            category_id=payload.category_id,
            category_name=payload.category_name,
            expense_date=payload.expense_date,
            expense_time=payload.expense_time,
            payment_method=payload.payment_method,
            description=payload.description,
            source=payload.source,
            external_ref=payload.external_ref,
            deduplicate_exact=(payload.source != "manual" and payload.external_ref is None),
        )

    def ingest_from_adapter(
        self,
        adapter: TransactionSourceAdapter,
        raw_payload: Any,
    ) -> Optional[Expense]:
        """Parse a raw external event via an adapter and ingest it if valid."""
        parsed = adapter.parse(raw_payload)
        if parsed is None:
            return None
        return self.ingest_transaction(parsed)
