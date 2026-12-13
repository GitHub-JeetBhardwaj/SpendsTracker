"""Shared pytest fixtures for SmartSpend AI test suite."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pytest

from app.database.db_manager import DatabaseManager
from app.services.analytics_service import AnalyticsService
from app.services.backup_service import BackupService
from app.services.budget_service import BudgetService
from app.services.expense_service import ExpenseService
from app.services.insights_service import InsightsService
from app.services.notification_service import NotificationService
from app.services.settings_service import SettingsService


@dataclass
class DispatchedNotification:
    title: str
    message: str
    notification_id: int


class RecordingDispatcher:
    """In-memory notification dispatcher for deterministic automated testing."""

    def __init__(self) -> None:
        self.items: list[DispatchedNotification] = []

    def dispatch(self, title: str, message: str, notification_id: int = 1001) -> str:
        self.items.append(DispatchedNotification(title=title, message=message, notification_id=notification_id))
        return "test_recorder"


class MutableClock:
    """Controllable date clock for testing period transitions."""

    def __init__(self, current: date) -> None:
        self.current = current

    def __call__(self) -> date:
        return self.current


@pytest.fixture
def app_ctx():
    """Provide an isolated in-memory database and wired SmartSpend AI service suite."""
    db = DatabaseManager(":memory:")
    settings = SettingsService(db)
    expenses = ExpenseService(db)
    budgets = BudgetService(db, expenses, settings)
    clock = MutableClock(date(2026, 12, 13))
    dispatcher = RecordingDispatcher()
    notifications = NotificationService(
        db, budgets, settings, dispatcher=dispatcher, clock_fn=clock
    )
    expenses.register_mutation_listener(notifications.handle_expense_mutation)
    analytics = AnalyticsService(db, expenses, budgets, settings)
    insights = InsightsService(expenses, budgets, analytics, settings)
    backup = BackupService(db)

    yield {
        "db": db,
        "settings": settings,
        "expenses": expenses,
        "budgets": budgets,
        "notifications": notifications,
        "dispatcher": dispatcher,
        "clock": clock,
        "analytics": analytics,
        "insights": insights,
        "backup": backup,
    }
    db.close()
