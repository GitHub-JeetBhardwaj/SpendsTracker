"""Android background monitoring service entry point for Buildozer.

Configured via `services = monitor:service/main.py:sticky` in buildozer.spec.
On Android, runs periodic budget threshold checks and daily reminder notifications
directly against the shared SQLite database even when the UI activity is closed,
subject to Android Doze / OEM battery optimization constraints.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime

from app.database.db_manager import DatabaseManager
from app.services.budget_service import BudgetService
from app.services.expense_service import ExpenseService
from app.services.notification_service import AndroidAndPlyerDispatcher, NotificationService
from app.services.settings_service import SettingsService
from app.utils.validators import format_currency

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("smartspend.service")


def run_once(db: DatabaseManager | None = None) -> None:
    """Execute one background check cycle (usable by service loop or scheduled worker)."""
    db = db or DatabaseManager()
    settings = SettingsService(db)
    expenses = ExpenseService(db)
    budgets = BudgetService(db, expenses, settings)
    dispatcher = AndroidAndPlyerDispatcher()
    notifications = NotificationService(db, budgets, settings, dispatcher=dispatcher)

    # 1. Evaluate all active budget thresholds for today
    notifications.evaluate_all_budgets()

    # 2. Check optional daily evening spending summary reminder
    if settings.get_bool("daily_reminder_enabled", True):
        reminder_time = settings.get("daily_reminder_time", "21:00")
        now_local = datetime.now()
        today_key = f"reminder-{now_local.date().isoformat()}"
        try:
            hh, mm = [int(x) for x in reminder_time.split(":")[:2]]
        except Exception:
            hh, mm = 21, 0

        if (now_local.hour, now_local.minute) >= (hh, mm):
            if not notifications.has_sent_threshold("daily", today_key, 0):
                summary = budgets.get_dashboard_summary()
                spent_str = format_currency(summary.today_spent, summary.currency_symbol)
                rem_str = format_currency(summary.daily_status.remaining_budget, summary.currency_symbol)
                title = "Daily Spending Summary"
                if summary.daily_status.status_level != "unconfigured":
                    msg = f"Today's spending: {spent_str}. Daily budget remaining: {rem_str}."
                else:
                    msg = f"Today's total spending: {spent_str}. Set a daily budget to track limits."
                via = dispatcher.dispatch(title, msg, notification_id=2026)
                notifications._record_notification(
                    "daily",
                    None,
                    today_key,
                    0,
                    summary.today_spent,
                    summary.daily_status.configured_budget,
                    title,
                    msg,
                    via,
                )


def main() -> None:
    logger.info("SmartSpend AI Android background monitor started.")
    while True:
        try:
            run_once()
        except Exception as exc:
            logger.exception("Error in background monitor cycle: %s", exc)
        # Check every 15 minutes while service is alive
        time.sleep(900)


if __name__ == "__main__":
    main()
