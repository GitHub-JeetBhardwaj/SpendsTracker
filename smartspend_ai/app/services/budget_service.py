"""Budget configuration, real-time evaluation, and dashboard aggregation service."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Optional

from app.database.db_manager import DatabaseManager
from app.database.models import Budget, BudgetStatus, Expense
from app.services.expense_service import ExpenseService, NotFoundError
from app.services.settings_service import SettingsService
from app.utils.constants import BUDGET_PERIODS
from app.utils.date_utils import get_period_bounds
from app.utils.validators import ValidationError, validate_amount

logger = logging.getLogger(__name__)


@dataclass
class DashboardSummary:
    """Aggregated real-time financial state for the home dashboard."""

    ref_date: str
    currency_symbol: str
    today_spent: float
    daily_status: BudgetStatus
    weekly_status: BudgetStatus
    monthly_status: BudgetStatus
    monthly_savings: float
    category_statuses: list[BudgetStatus]
    recent_expenses: list[Expense]


class BudgetService:
    """Manages daily, weekly, monthly, and category-wise budgets and calculations."""

    def __init__(
        self,
        db: DatabaseManager,
        expense_service: ExpenseService,
        settings_service: SettingsService,
    ) -> None:
        self.db = db
        self.expense_service = expense_service
        self.settings_service = settings_service

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _row_to_budget(row: Any) -> Budget:
        return Budget(
            id=int(row["id"]),
            period_type=str(row["period_type"]),
            category_id=int(row["category_id"]) if row["category_id"] is not None else None,
            category_name=row["category_name"],
            amount=float(row["amount"]),
            is_active=bool(row["is_active"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def set_budget(
        self,
        period_type: str,
        amount: float | int | str,
        category_id: Optional[int] = None,
        is_active: bool = True,
    ) -> Budget:
        """Create or update a daily, weekly, monthly, or category_monthly budget."""
        if period_type not in BUDGET_PERIODS:
            raise ValidationError(f"Invalid budget period_type: {period_type!r}")
        if period_type == "category_monthly":
            if category_id is None:
                raise ValidationError("category_id is required for category_monthly budgets.")
            self.expense_service.get_category(category_id)
        else:
            category_id = None

        clean_amount = validate_amount(amount, allow_zero=True)
        now = self._utc_now()
        active_int = 1 if is_active else 0

        with self.db.transaction() as conn:
            existing = conn.execute(
                """
                SELECT id FROM budgets
                WHERE period_type = ? AND IFNULL(category_id, -1) = IFNULL(?, -1)
                """,
                (period_type, category_id),
            ).fetchone()
            if existing is not None:
                conn.execute(
                    """
                    UPDATE budgets
                    SET amount = ?, is_active = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (clean_amount, active_int, now, int(existing["id"])),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO budgets (period_type, category_id, amount, is_active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (period_type, category_id, clean_amount, active_int, now, now),
                )

        budget = self.get_budget(period_type, category_id)
        if budget is None:
            raise NotFoundError("Failed to retrieve saved budget.")
        return budget

    def get_budget(
        self,
        period_type: str,
        category_id: Optional[int] = None,
    ) -> Optional[Budget]:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT b.*, c.name AS category_name
                FROM budgets b
                LEFT JOIN categories c ON c.id = b.category_id
                WHERE b.period_type = ? AND IFNULL(b.category_id, -1) = IFNULL(?, -1)
                """,
                (period_type, category_id),
            ).fetchone()
        return self._row_to_budget(row) if row is not None else None

    def delete_budget(self, period_type: str, category_id: Optional[int] = None) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                DELETE FROM budgets
                WHERE period_type = ? AND IFNULL(category_id, -1) = IFNULL(?, -1)
                """,
                (period_type, category_id),
            )

    def list_budgets(self, include_inactive: bool = False) -> list[Budget]:
        where_sql = "" if include_inactive else "WHERE b.is_active = 1"
        with self.db.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT b.*, c.name AS category_name
                FROM budgets b
                LEFT JOIN categories c ON c.id = b.category_id
                {where_sql}
                ORDER BY
                    CASE b.period_type
                        WHEN 'daily' THEN 1
                        WHEN 'weekly' THEN 2
                        WHEN 'monthly' THEN 3
                        ELSE 4
                    END,
                    c.name ASC
                """
            ).fetchall()
        return [self._row_to_budget(r) for r in rows]

    def get_total_spent(
        self,
        start_date: str,
        end_date: str,
        category_id: Optional[int] = None,
    ) -> float:
        with self.db.connection() as conn:
            if category_id is not None:
                row = conn.execute(
                    """
                    SELECT COALESCE(SUM(amount), 0.0) AS total
                    FROM expenses
                    WHERE expense_date >= ? AND expense_date <= ? AND category_id = ?
                    """,
                    (start_date, end_date, category_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT COALESCE(SUM(amount), 0.0) AS total
                    FROM expenses
                    WHERE expense_date >= ? AND expense_date <= ?
                    """,
                    (start_date, end_date),
                ).fetchone()
        return round(float(row["total"]) if row else 0.0, 2)

    def calculate_budget_status(
        self,
        period_type: str,
        ref: Optional[date | datetime | str] = None,
        category_id: Optional[int] = None,
        tz_name: Optional[str] = None,
    ) -> BudgetStatus:
        """Compute configured, spent, remaining, utilization %, and alert level."""
        week_start = self.settings_service.get_week_start_day()
        bounds = get_period_bounds(period_type, ref=ref, week_start=week_start, tz_name=tz_name)
        budget = self.get_budget(period_type, category_id=category_id)
        spent = self.get_total_spent(bounds.start_str, bounds.end_str, category_id=category_id)

        cat_name = budget.category_name if budget else None
        if category_id is not None and cat_name is None:
            try:
                cat_name = self.expense_service.get_category(category_id).name
            except NotFoundError:
                cat_name = None

        if budget is None or not budget.is_active:
            return BudgetStatus(
                period_type=period_type,
                period_key=bounds.period_key,
                configured_budget=0.0,
                spent_amount=spent,
                remaining_budget=0.0,
                utilization_pct=0.0,
                exceeded_amount=0.0,
                status_level="unconfigured",
                category_id=category_id,
                category_name=cat_name,
                is_zero_budget=False,
            )

        configured = round(budget.amount, 2)
        remaining = round(configured - spent, 2)
        exceeded = round(max(0.0, spent - configured), 2)

        if configured == 0.0:
            utilization = 100.0 if spent > 0 else 0.0
            level = "exceeded" if spent > 0 else "normal"
            return BudgetStatus(
                period_type=period_type,
                period_key=bounds.period_key,
                configured_budget=0.0,
                spent_amount=spent,
                remaining_budget=remaining,
                utilization_pct=utilization,
                exceeded_amount=exceeded,
                status_level=level,
                category_id=category_id,
                category_name=cat_name,
                is_zero_budget=True,
            )

        utilization = round((spent / configured) * 100.0, 2)
        if utilization > 100.0 or spent >= configured:
            level = "exceeded"
        elif utilization >= 90.0:
            level = "critical"
        elif utilization >= 75.0:
            level = "warning"
        elif utilization >= 50.0:
            level = "info"
        else:
            level = "normal"

        return BudgetStatus(
            period_type=period_type,
            period_key=bounds.period_key,
            configured_budget=configured,
            spent_amount=spent,
            remaining_budget=remaining,
            utilization_pct=utilization,
            exceeded_amount=exceeded,
            status_level=level,
            category_id=category_id,
            category_name=cat_name,
            is_zero_budget=False,
        )

    def get_category_budget_statuses(
        self,
        ref: Optional[date | datetime | str] = None,
        tz_name: Optional[str] = None,
    ) -> list[BudgetStatus]:
        statuses: list[BudgetStatus] = []
        for budget in self.list_budgets(include_inactive=False):
            if budget.period_type == "category_monthly" and budget.category_id is not None:
                statuses.append(
                    self.calculate_budget_status(
                        "category_monthly",
                        ref=ref,
                        category_id=budget.category_id,
                        tz_name=tz_name,
                    )
                )
        return statuses

    def get_dashboard_summary(
        self,
        ref: Optional[date | datetime | str] = None,
        recent_limit: int = 8,
        tz_name: Optional[str] = None,
    ) -> DashboardSummary:
        _, symbol = self.settings_service.get_currency()
        daily = self.calculate_budget_status("daily", ref=ref, tz_name=tz_name)
        weekly = self.calculate_budget_status("weekly", ref=ref, tz_name=tz_name)
        monthly = self.calculate_budget_status("monthly", ref=ref, tz_name=tz_name)
        categories = self.get_category_budget_statuses(ref=ref, tz_name=tz_name)
        recent = self.expense_service.list_expenses(sort_by="date_desc", limit=recent_limit)

        monthly_savings = (
            round(max(0.0, monthly.configured_budget - monthly.spent_amount), 2)
            if monthly.status_level != "unconfigured"
            else 0.0
        )

        return DashboardSummary(
            ref_date=daily.period_key,
            currency_symbol=symbol,
            today_spent=daily.spent_amount,
            daily_status=daily,
            weekly_status=weekly,
            monthly_status=monthly,
            monthly_savings=monthly_savings,
            category_statuses=categories,
            recent_expenses=recent,
        )
