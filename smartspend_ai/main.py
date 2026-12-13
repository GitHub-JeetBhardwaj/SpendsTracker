"""SmartSpend AI - Main Application Entry Point."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional


def _ensure_writable_runtime_dirs() -> None:
    """Ensure KIVY_HOME and MPLCONFIGDIR point to writable locations on desktop/sandbox."""
    if "ANDROID_ARGUMENT" in os.environ:
        return
    base = Path(__file__).resolve().parent
    kivy_default = Path.home() / ".kivy"
    try:
        kivy_default.mkdir(parents=True, exist_ok=True)
        probe = kivy_default / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except Exception:
        fallback = base / ".kivy_home"
        fallback.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("KIVY_HOME", str(fallback))

    mpl_default = Path.home() / ".matplotlib"
    try:
        mpl_default.mkdir(parents=True, exist_ok=True)
        probe_m = mpl_default / ".write_test"
        probe_m.write_text("ok", encoding="utf-8")
        probe_m.unlink(missing_ok=True)
    except Exception:
        mpl_fallback = base / ".mpl_config"
        mpl_fallback.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("MPLCONFIGDIR", str(mpl_fallback))


_ensure_writable_runtime_dirs()

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.utils import get_color_from_hex, platform
from kivymd.app import MDApp
from kivymd.uix.bottomnavigation import MDBottomNavigation, MDBottomNavigationItem
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.screen import MDScreen
from kivymd.uix.screenmanager import MDScreenManager
from kivymd.uix.toolbar import MDTopAppBar

from app.database.db_manager import DatabaseManager
from app.database.models import Expense
from app.screens import show_toast
from app.screens.add_expense import AddExpenseScreen
from app.screens.analytics import AnalyticsScreen
from app.screens.budgets import BudgetsScreen
from app.screens.dashboard import DashboardScreen
from app.screens.expenses import ExpensesScreen
from app.screens.settings import SettingsScreen
from app.services.analytics_service import AnalyticsService
from app.services.backup_service import BackupService
from app.services.budget_service import BudgetService
from app.services.expense_service import ExpenseService
from app.services.insights_service import InsightsService
from app.services.notification_service import AndroidAndPlyerDispatcher, NotificationService
from app.services.settings_service import SettingsService
from app.utils.constants import APP_NAME, PALETTE

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("smartspend.app")

if platform not in ("android", "ios"):
    Window.size = (420, 780)


class SmartSpendApp(MDApp):
    """Main KivyMD application orchestrating services, screens, and theme."""

    def __init__(self, db_path: Optional[str | Path] = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self.title = APP_NAME
        self._custom_db_path = db_path

        # Core service container
        self.db = DatabaseManager(db_path=self._custom_db_path)
        self.settings_service = SettingsService(self.db)
        self.expense_service = ExpenseService(self.db)
        self.budget_service = BudgetService(self.db, self.expense_service, self.settings_service)
        self.dispatcher = AndroidAndPlyerDispatcher(in_app_callback=self._on_in_app_alert)
        self.notification_service = NotificationService(
            self.db,
            self.budget_service,
            self.settings_service,
            dispatcher=self.dispatcher,
        )
        self.expense_service.register_mutation_listener(self.notification_service.handle_expense_mutation)

        self.analytics_service = AnalyticsService(
            self.db, self.expense_service, self.budget_service, self.settings_service
        )
        self.insights_service = InsightsService(
            self.expense_service, self.budget_service, self.analytics_service, self.settings_service
        )
        self.backup_service = BackupService(self.db)

        self.root_sm: Optional[MDScreenManager] = None
        self.bottom_nav: Optional[MDBottomNavigation] = None
        self.top_bar: Optional[MDTopAppBar] = None
        self.dashboard_screen: Optional[DashboardScreen] = None
        self.expenses_screen: Optional[ExpensesScreen] = None
        self.budgets_screen: Optional[BudgetsScreen] = None
        self.analytics_screen: Optional[AnalyticsScreen] = None
        self.settings_screen: Optional[SettingsScreen] = None
        self.add_expense_screen: Optional[AddExpenseScreen] = None

    @property
    def currency_symbol(self) -> str:
        _, sym = self.settings_service.get_currency()
        return sym

    def _on_in_app_alert(self, title: str, message: str) -> None:
        Clock.schedule_once(lambda *_dt: show_toast(f"{title} — {message}"), 0.1)

    def apply_theme_mode(self, mode: str) -> None:
        normalized = "Dark" if mode.lower() == "dark" else "Light"
        self.theme_cls.theme_style = normalized
        self.theme_cls.primary_palette = "Indigo"
        self.theme_cls.accent_palette = "Teal"
        self.refresh_all_screens()

    def build(self):
        self.theme_cls.primary_palette = "Indigo"
        self.theme_cls.accent_palette = "Teal"
        self.theme_cls.theme_style = self.settings_service.get_theme_mode()

        self.root_sm = MDScreenManager()

        main_screen = MDScreen(name="main")
        main_layout = MDBoxLayout(orientation="vertical")

        self.top_bar = MDTopAppBar(
            title=APP_NAME,
            elevation=2,
            md_bg_color=get_color_from_hex(PALETTE["primary"]),
            specific_text_color=(1, 1, 1, 1),
            right_action_items=[
                ["plus-circle-outline", lambda *_a: self.open_add_expense()],
            ],
        )
        main_layout.add_widget(self.top_bar)

        self.bottom_nav = MDBottomNavigation(
            selected_color_background=get_color_from_hex(PALETTE["secondary"]),
            text_color_active=get_color_from_hex(PALETTE["secondary"]),
        )

        self.dashboard_screen = DashboardScreen(name="dashboard_view")
        self.expenses_screen = ExpensesScreen(name="expenses_view")
        self.budgets_screen = BudgetsScreen(name="budgets_view")
        self.analytics_screen = AnalyticsScreen(name="analytics_view")
        self.settings_screen = SettingsScreen(name="settings_view")

        tabs = [
            ("dashboard", "Home", "view-dashboard", self.dashboard_screen),
            ("expenses", "Expenses", "format-list-bulleted", self.expenses_screen),
            ("budgets", "Budgets", "wallet", self.budgets_screen),
            ("analytics", "Analytics", "chart-donut", self.analytics_screen),
            ("settings", "Settings", "cog", self.settings_screen),
        ]
        for tab_name, label, icon_name, screen_widget in tabs:
            item = MDBottomNavigationItem(
                name=tab_name,
                text=label,
                icon=icon_name,
            )
            item.add_widget(screen_widget)
            item.bind(on_tab_press=lambda _inst, s=screen_widget: s.refresh())
            self.bottom_nav.add_widget(item)

        main_layout.add_widget(self.bottom_nav)
        main_screen.add_widget(main_layout)

        self.add_expense_screen = AddExpenseScreen(name="add_expense")
        self.root_sm.add_widget(main_screen)
        self.root_sm.add_widget(self.add_expense_screen)

        Window.bind(on_keyboard=self._on_keyboard)
        Clock.schedule_once(lambda *_dt: self.refresh_all_screens(), 0)
        return self.root_sm

    def on_start(self) -> None:
        if platform == "android":
            self.dispatcher.request_android_permissions()
            self._start_android_background_service()
        self.notification_service.evaluate_all_budgets()

    def _start_android_background_service(self) -> None:
        try:
            from jnius import autoclass

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            service_cls = autoclass("org.smartspend.smartspendai.ServiceMonitor")
            activity = PythonActivity.mActivity
            if activity is not None:
                service_cls.start(activity, "")
                logger.info("Started Android background monitor service.")
        except Exception as exc:
            logger.debug("Android background service start skipped/unavailable: %s", exc)

    def _on_keyboard(self, _window, key: int, *_args) -> bool:
        if key == 27 and self.root_sm and self.root_sm.current == "add_expense":
            self.close_add_expense()
            return True
        return False

    def switch_tab(self, tab_name: str) -> None:
        if self.bottom_nav is not None:
            self.bottom_nav.switch_tab(tab_name)
        self.refresh_all_screens()

    def open_add_expense(self, expense: Optional[Expense] = None) -> None:
        if self.add_expense_screen is None or self.root_sm is None:
            return
        self.add_expense_screen.load_expense(expense)
        self.root_sm.transition.direction = "left"
        self.root_sm.current = "add_expense"

    def close_add_expense(self) -> None:
        if self.root_sm is not None:
            self.root_sm.transition.direction = "right"
            self.root_sm.current = "main"

    def refresh_all_screens(self) -> None:
        for scr in (
            self.dashboard_screen,
            self.expenses_screen,
            self.budgets_screen,
            self.analytics_screen,
            self.settings_screen,
        ):
            if scr is not None:
                scr.refresh()

    def get_export_directory(self) -> str:
        if platform == "android":
            try:
                from android.storage import primary_external_storage_path

                p = Path(primary_external_storage_path()) / "Download" / "SmartSpendAI"
                p.mkdir(parents=True, exist_ok=True)
                return str(p)
            except Exception:
                pass
        p = Path(__file__).resolve().parent / "exports"
        p.mkdir(parents=True, exist_ok=True)
        return str(p)

    def on_stop(self) -> None:
        self.db.close()


if __name__ == "__main__":
    SmartSpendApp().run()
