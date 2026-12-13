"""Intelligent budget notification engine and Android/Plyer dispatchers."""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any, Callable, Optional, Protocol

from app.database.db_manager import DatabaseManager
from app.database.models import BudgetStatus, NotificationRecord
from app.services.budget_service import BudgetService
from app.services.expense_service import ExpenseMutationEvent
from app.services.settings_service import SettingsService
from app.utils.date_utils import get_period_bounds, normalize_to_local_date
from app.utils.validators import format_currency

logger = logging.getLogger(__name__)


class NotificationDispatcher(Protocol):
    """Protocol for platform-specific notification delivery."""

    def dispatch(self, title: str, message: str, notification_id: int = 1001) -> str:
        """Deliver notification and return delivery mechanism identifier."""


class AndroidAndPlyerDispatcher:
    """Delivers OS notifications via Android pyjnius APIs or Plyer fallback."""

    CHANNEL_ID = "smartspend_budget_alerts"
    CHANNEL_NAME = "SmartSpend Budget Alerts"

    def __init__(self, in_app_callback: Optional[Callable[[str, str], None]] = None) -> None:
        self.in_app_callback = in_app_callback
        self._channel_created = False

    @staticmethod
    def is_android() -> bool:
        try:
            from kivy.utils import platform

            return platform == "android"
        except Exception:
            return False

    def request_android_permissions(self) -> bool:
        """Request POST_NOTIFICATIONS runtime permission on Android 13+ (API 33+)."""
        if not self.is_android():
            return True
        try:
            from jnius import autoclass
            from android.permissions import Permission, check_permission, request_permissions

            BuildVersion = autoclass("android.os.Build$VERSION")
            if BuildVersion.SDK_INT >= 33:
                post_perm = getattr(Permission, "POST_NOTIFICATIONS", "android.permission.POST_NOTIFICATIONS")
                if not check_permission(post_perm):
                    request_permissions([post_perm])
                    return False
            return True
        except Exception as exc:
            logger.warning("Android permission check skipped/failed: %s", exc)
            return False

    def _dispatch_android_jnius(self, title: str, message: str, notification_id: int) -> bool:
        """Send notification using Android NotificationChannel (API 26+) and Builder."""
        try:
            from jnius import autoclass

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Context = autoclass("android.content.Context")
            NotificationManager = autoclass("android.app.NotificationManager")
            NotificationBuilder = autoclass("android.app.Notification$Builder")
            BuildVersion = autoclass("android.os.Build$VERSION")
            Intent = autoclass("android.content.Intent")
            PendingIntent = autoclass("android.app.PendingIntent")
            String = autoclass("java.lang.String")

            activity = PythonActivity.mActivity
            if activity is None:
                return False

            context = activity.getApplicationContext()
            manager = context.getSystemService(Context.NOTIFICATION_SERVICE)

            if BuildVersion.SDK_INT >= 26 and not self._channel_created:
                NotificationChannel = autoclass("android.app.NotificationChannel")
                channel = NotificationChannel(
                    String(self.CHANNEL_ID),
                    String(self.CHANNEL_NAME),
                    NotificationManager.IMPORTANCE_HIGH,
                )
                channel.setDescription(String("Real-time budget threshold and overspending alerts"))
                manager.createNotificationChannel(channel)
                self._channel_created = True

            if BuildVersion.SDK_INT >= 26:
                builder = NotificationBuilder(context, String(self.CHANNEL_ID))
            else:
                builder = NotificationBuilder(context)

            launch_intent = Intent(context, PythonActivity)
            launch_intent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP)
            pi_flags = PendingIntent.FLAG_UPDATE_CURRENT
            if BuildVersion.SDK_INT >= 23:
                pi_flags |= PendingIntent.FLAG_IMMUTABLE
            pending_intent = PendingIntent.getActivity(context, 0, launch_intent, pi_flags)

            app_info = context.getApplicationInfo()
            builder.setContentTitle(String(title))
            builder.setContentText(String(message))
            builder.setSmallIcon(app_info.icon)
            builder.setAutoCancel(True)
            builder.setContentIntent(pending_intent)

            try:
                BigTextStyle = autoclass("android.app.Notification$BigTextStyle")
                builder.setStyle(BigTextStyle().bigText(String(message)))
            except Exception:
                pass

            manager.notify(int(notification_id), builder.build())
            return True
        except Exception as exc:
            logger.warning("Android pyjnius notification failed, falling back to plyer: %s", exc)
            return False

    def _dispatch_plyer(self, title: str, message: str) -> bool:
        try:
            from plyer import notification

            notification.notify(
                title=title,
                message=message,
                app_name="SmartSpend AI",
                timeout=8,
            )
            return True
        except Exception as exc:
            logger.debug("Plyer notification unavailable in this environment: %s", exc)
            return False

    def dispatch(self, title: str, message: str, notification_id: int = 1001) -> str:
        if self.in_app_callback is not None:
            try:
                self.in_app_callback(title, message)
            except Exception as exc:
                logger.warning("In-app notification callback failed: %s", exc)

        if self.is_android() and self._dispatch_android_jnius(title, message, notification_id):
            return "android_jnius"
        if self._dispatch_plyer(title, message):
            return "plyer"
        return "in_app"


class NotificationService:
    """Evaluates budget utilization and dispatches deduplicated threshold alerts."""

    def __init__(
        self,
        db: DatabaseManager,
        budget_service: BudgetService,
        settings_service: SettingsService,
        dispatcher: Optional[NotificationDispatcher] = None,
        clock_fn: Optional[Callable[[], date]] = None,
    ) -> None:
        self.db = db
        self.budget_service = budget_service
        self.settings_service = settings_service
        self.dispatcher = dispatcher or AndroidAndPlyerDispatcher()
        self.clock_fn = clock_fn or (lambda: datetime.now().date())

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _scope_label(scope_type: str, category_name: Optional[str] = None) -> tuple[str, str]:
        if scope_type == "category" and category_name:
            return f"{category_name}", f"{category_name.lower()} monthly"
        mapping = {
            "daily": ("Daily", "daily"),
            "weekly": ("Weekly", "weekly"),
            "monthly": ("Monthly", "monthly"),
        }
        return mapping.get(scope_type, ("Budget", "budget"))

    def _build_alert_copy(
        self,
        scope_type: str,
        status: BudgetStatus,
        threshold_pct: int,
        currency_symbol: str,
    ) -> tuple[str, str]:
        cap_scope, lower_scope = self._scope_label(scope_type, status.category_name)
        spent_str = format_currency(status.spent_amount, currency_symbol)
        budget_str = format_currency(status.configured_budget, currency_symbol)

        if status.spent_amount > status.configured_budget:
            exceeded_str = format_currency(status.exceeded_amount, currency_symbol)
            title = "Budget Exceeded!" if scope_type == "daily" else f"{cap_scope} Budget Exceeded!"
            message = (
                f"Your expenditure is {spent_str}. "
                f"You have exceeded your {lower_scope} budget by {exceeded_str}."
            )
            return title, message

        rem_str = format_currency(max(0.0, status.remaining_budget), currency_symbol)
        if threshold_pct >= 100:
            title = f"{cap_scope} Budget Reached!"
            message = (
                f"You have spent {spent_str} out of your {budget_str} {lower_scope} budget. "
                f"{format_currency(0, currency_symbol)} remains."
            )
        elif threshold_pct >= 90:
            title = f"{cap_scope} Budget Alert!"
            message = (
                f"You have spent {spent_str} out of your {budget_str} {lower_scope} budget. "
                f"Only {rem_str} remains."
            )
        elif threshold_pct >= 75:
            title = f"{cap_scope} Spending Warning"
            message = (
                f"You have spent {spent_str} ({status.utilization_pct:.0f}%) of your "
                f"{budget_str} {lower_scope} budget. {rem_str} remains."
            )
        else:
            title = f"{cap_scope} Budget Update"
            message = (
                f"You have spent {spent_str} ({status.utilization_pct:.0f}%) of your "
                f"{budget_str} {lower_scope} budget. {rem_str} remains."
            )
        return title, message

    def has_sent_threshold(
        self,
        scope_type: str,
        period_key: str,
        threshold_pct: int,
        category_id: Optional[int] = None,
    ) -> bool:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT 1 FROM notification_history
                WHERE scope_type = ?
                  AND IFNULL(category_id, -1) = IFNULL(?, -1)
                  AND period_key = ?
                  AND threshold_pct = ?
                """,
                (scope_type, category_id, period_key, threshold_pct),
            ).fetchone()
        return row is not None

    def _record_notification(
        self,
        scope_type: str,
        category_id: Optional[int],
        period_key: str,
        threshold_pct: int,
        spent_amount: float,
        budget_amount: float,
        title: str,
        message: str,
        delivered_via: str,
    ) -> Optional[NotificationRecord]:
        now = self._utc_now()
        with self.db.transaction() as conn:
            existing = conn.execute(
                """
                SELECT id FROM notification_history
                WHERE scope_type = ?
                  AND IFNULL(category_id, -1) = IFNULL(?, -1)
                  AND period_key = ?
                  AND threshold_pct = ?
                """,
                (scope_type, category_id, period_key, threshold_pct),
            ).fetchone()
            if existing is not None:
                return None

            cursor = conn.execute(
                """
                INSERT INTO notification_history (
                    scope_type, category_id, period_key, threshold_pct,
                    spent_amount, budget_amount, title, message, delivered_via, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scope_type,
                    category_id,
                    period_key,
                    threshold_pct,
                    spent_amount,
                    budget_amount,
                    title,
                    message,
                    delivered_via,
                    now,
                ),
            )
            rec_id = int(cursor.lastrowid)

        return NotificationRecord(
            id=rec_id,
            scope_type=scope_type,
            category_id=category_id,
            period_key=period_key,
            threshold_pct=threshold_pct,
            spent_amount=spent_amount,
            budget_amount=budget_amount,
            title=title,
            message=message,
            delivered_via=delivered_via,
            created_at=now,
        )

    def _is_scope_enabled(self, scope_type: str) -> bool:
        if not self.settings_service.get_bool("notifications_enabled", True):
            return False
        key_map = {
            "daily": "notify_daily",
            "weekly": "notify_weekly",
            "monthly": "notify_monthly",
            "category": "notify_category",
        }
        return self.settings_service.get_bool(key_map.get(scope_type, "notifications_enabled"), True)

    def _evaluate_scope(
        self,
        scope_type: str,
        status: BudgetStatus,
        currency_symbol: str,
        thresholds: list[int],
    ) -> Optional[NotificationRecord]:
        if not self._is_scope_enabled(scope_type):
            return None
        if status.status_level == "unconfigured":
            return None
        if status.configured_budget <= 0:
            if status.spent_amount <= 0:
                return None
            # Zero budget exceeded
            if self.has_sent_threshold(scope_type, status.period_key, 100, status.category_id):
                return None
            title, message = self._build_alert_copy(scope_type, status, 100, currency_symbol)
            via = self.dispatcher.dispatch(title, message, notification_id=hash((scope_type, status.category_id, 100)) & 0x7FFF)
            return self._record_notification(
                scope_type,
                status.category_id,
                status.period_key,
                100,
                status.spent_amount,
                status.configured_budget,
                title,
                message,
                via,
            )

        crossed = [t for t in thresholds if status.utilization_pct >= t]
        if not crossed:
            return None

        unnotified = [
            t
            for t in crossed
            if not self.has_sent_threshold(scope_type, status.period_key, t, status.category_id)
        ]
        if not unnotified:
            return None

        highest = max(unnotified)
        title, message = self._build_alert_copy(scope_type, status, highest, currency_symbol)
        notif_id = abs(hash((scope_type, status.category_id, status.period_key, highest))) % 90000 + 1000
        via = self.dispatcher.dispatch(title, message, notification_id=notif_id)

        # Mark lower unnotified thresholds in the same jump as superseded so they do not fire later.
        for lower in unnotified:
            if lower < highest:
                self._record_notification(
                    scope_type,
                    status.category_id,
                    status.period_key,
                    lower,
                    status.spent_amount,
                    status.configured_budget,
                    title,
                    f"Superseded by {highest}% threshold alert.",
                    "superseded",
                )

        return self._record_notification(
            scope_type,
            status.category_id,
            status.period_key,
            highest,
            status.spent_amount,
            status.configured_budget,
            title,
            message,
            via,
        )

    def evaluate_all_budgets(
        self,
        ref_date: Optional[date | datetime | str] = None,
        category_id: Optional[int] = None,
    ) -> list[NotificationRecord]:
        """Evaluate daily, weekly, monthly, and optional category budgets for `ref_date`."""
        target_date = normalize_to_local_date(ref_date) if ref_date is not None else self.clock_fn()
        _, symbol = self.settings_service.get_currency()
        thresholds = self.settings_service.get_notification_thresholds()
        sent: list[NotificationRecord] = []

        for scope, period_type, cat_id in [
            ("daily", "daily", None),
            ("weekly", "weekly", None),
            ("monthly", "monthly", None),
        ]:
            status = self.budget_service.calculate_budget_status(period_type, ref=target_date)
            record = self._evaluate_scope(scope, status, symbol, thresholds)
            if record is not None:
                sent.append(record)

        if category_id is not None:
            cat_status = self.budget_service.calculate_budget_status(
                "category_monthly", ref=target_date, category_id=category_id
            )
            record = self._evaluate_scope("category", cat_status, symbol, thresholds)
            if record is not None:
                sent.append(record)

        return sent

    def handle_expense_mutation(self, event: ExpenseMutationEvent) -> list[NotificationRecord]:
        """React to expense create/update/delete without false notifications on reductions."""
        if event.action == "delete":
            return []

        ref_today = self.clock_fn()
        exp_date = normalize_to_local_date(event.expense.expense_date)
        week_start = self.settings_service.get_week_start_day()

        # Determine if this mutation actually increased spending in each active current period.
        if event.action == "update" and event.previous_expense is not None:
            prev = event.previous_expense
            curr = event.expense
            prev_date = normalize_to_local_date(prev.expense_date)

            # Evaluate only scopes where current period spending increased.
            sent: list[NotificationRecord] = []
            _, symbol = self.settings_service.get_currency()
            thresholds = self.settings_service.get_notification_thresholds()

            checks = [
                ("daily", "daily", None),
                ("weekly", "weekly", None),
                ("monthly", "monthly", None),
                ("category", "category_monthly", curr.category_id),
            ]
            for scope, period_type, cat_id in checks:
                bounds = get_period_bounds(period_type, ref=ref_today, week_start=week_start)
                curr_in_period = bounds.start_date <= exp_date <= bounds.end_date
                if not curr_in_period:
                    continue
                prev_in_period = bounds.start_date <= prev_date <= bounds.end_date
                if cat_id is not None:
                    prev_matched = prev_in_period and (prev.category_id == cat_id)
                else:
                    prev_matched = prev_in_period

                prev_contrib = prev.amount if prev_matched else 0.0
                if curr.amount <= prev_contrib:
                    continue

                status = self.budget_service.calculate_budget_status(
                    period_type, ref=ref_today, category_id=cat_id
                )
                rec = self._evaluate_scope(scope, status, symbol, thresholds)
                if rec is not None:
                    sent.append(rec)
            return sent

        # Create action: evaluate only current periods that contain `exp_date`.
        sent = []
        _, symbol = self.settings_service.get_currency()
        thresholds = self.settings_service.get_notification_thresholds()
        checks = [
            ("daily", "daily", None),
            ("weekly", "weekly", None),
            ("monthly", "monthly", None),
            ("category", "category_monthly", event.expense.category_id),
        ]
        for scope, period_type, cat_id in checks:
            bounds = get_period_bounds(period_type, ref=ref_today, week_start=week_start)
            if bounds.start_date <= exp_date <= bounds.end_date:
                status = self.budget_service.calculate_budget_status(
                    period_type, ref=ref_today, category_id=cat_id
                )
                rec = self._evaluate_scope(scope, status, symbol, thresholds)
                if rec is not None:
                    sent.append(rec)
        return sent

    def list_history(self, limit: int = 50) -> list[NotificationRecord]:
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM notification_history
                WHERE delivered_via != 'superseded'
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            NotificationRecord(
                id=int(r["id"]),
                scope_type=str(r["scope_type"]),
                category_id=int(r["category_id"]) if r["category_id"] is not None else None,
                period_key=str(r["period_key"]),
                threshold_pct=int(r["threshold_pct"]),
                spent_amount=float(r["spent_amount"]),
                budget_amount=float(r["budget_amount"]),
                title=str(r["title"]),
                message=str(r["message"]),
                delivered_via=str(r["delivered_via"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]
