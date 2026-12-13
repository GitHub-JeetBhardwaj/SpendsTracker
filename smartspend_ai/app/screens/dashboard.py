"""Home Dashboard screen displaying real-time budget overview, quick actions, and recent transactions."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView
from kivy.utils import get_color_from_hex
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton
from kivymd.uix.card import MDCard
from kivymd.uix.gridlayout import MDGridLayout
from kivymd.uix.label import MDIcon, MDLabel
from kivymd.uix.progressbar import MDProgressBar

from app.database.models import Expense
from app.screens import SmartSpendBaseScreen, show_confirm_dialog, show_toast
from app.utils.constants import PALETTE
from app.utils.validators import format_currency
from app.widgets.expense_card import ExpenseCard


class DashboardScreen(SmartSpendBaseScreen):
    """Real-time home dashboard powered strictly by SQLite state."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.scroll = ScrollView()
        self.container = MDBoxLayout(
            orientation="vertical",
            spacing=dp(14),
            padding=(dp(14), dp(14), dp(14), dp(24)),
            size_hint_y=None,
        )
        self.container.bind(minimum_height=self.container.setter("height"))
        self.scroll.add_widget(self.container)
        self.add_widget(self.scroll)

    def _build_metric_tile(self, label: str, value: str, value_color: str = "#FFFFFF") -> MDBoxLayout:
        tile = MDBoxLayout(orientation="vertical", spacing=dp(2), adaptive_height=True)
        tile.add_widget(
            MDLabel(
                text=label,
                font_style="Caption",
                theme_text_color="Custom",
                text_color=(0.82, 0.88, 0.96, 1),
                adaptive_height=True,
            )
        )
        tile.add_widget(
            MDLabel(
                text=value,
                bold=True,
                font_style="Subtitle1",
                theme_text_color="Custom",
                text_color=get_color_from_hex(value_color),
                adaptive_height=True,
            )
        )
        return tile

    def _build_progress_row(self, title: str, status, symbol: str) -> MDBoxLayout:
        box = MDBoxLayout(orientation="vertical", spacing=dp(4), adaptive_height=True)
        header = MDBoxLayout(orientation="horizontal", adaptive_height=True)
        header.add_widget(
            MDLabel(
                text=title,
                font_style="Caption",
                bold=True,
                theme_text_color="Custom",
                text_color=(0.92, 0.96, 1, 1),
                adaptive_height=True,
            )
        )
        if status.status_level == "unconfigured":
            right_lbl = "Not Configured"
            pct = 0.0
            bar_color = "#78909C"
        else:
            right_lbl = f"{status.utilization_pct:.0f}% used"
            pct = min(100.0, max(0.0, status.utilization_pct))
            if status.status_level == "exceeded":
                bar_color = "#FF6E6E"
            elif status.status_level in ("critical", "warning"):
                bar_color = "#FFB74D"
            else:
                bar_color = "#4DB6AC"

        header.add_widget(
            MDLabel(
                text=right_lbl,
                font_style="Caption",
                halign="right",
                theme_text_color="Custom",
                text_color=get_color_from_hex(bar_color),
                adaptive_height=True,
            )
        )
        box.add_widget(header)
        box.add_widget(
            MDProgressBar(
                value=pct,
                color=get_color_from_hex(bar_color),
                size_hint_y=None,
                height=dp(7),
            )
        )
        return box

    def _build_quick_action(self, label: str, icon: str, color_hex: str, callback) -> MDCard:
        card = MDCard(
            orientation="vertical",
            size_hint_y=None,
            height=dp(76),
            padding=dp(8),
            spacing=dp(4),
            radius=[dp(14)],
            elevation=1,
            md_bg_color=get_color_from_hex(self.theme_colors["surface"]),
            on_release=lambda *_args: callback(),
        )
        card.add_widget(
            MDIcon(
                icon=icon,
                halign="center",
                font_size=dp(24),
                theme_text_color="Custom",
                text_color=get_color_from_hex(color_hex),
                pos_hint={"center_x": 0.5},
            )
        )
        card.add_widget(
            MDLabel(
                text=label,
                halign="center",
                font_style="Caption",
                bold=True,
                theme_text_color="Custom",
                text_color=get_color_from_hex(self.theme_colors["text_primary"]),
                adaptive_height=True,
            )
        )
        return card

    def refresh(self) -> None:
        self.apply_background()
        self.container.clear_widgets()
        app = self.app
        if app is None:
            return

        summary = app.budget_service.get_dashboard_summary(recent_limit=8)
        sym = summary.currency_symbol
        theme = self.theme_colors

        # 1. Hero Financial Overview Card
        hero = MDCard(
            orientation="vertical",
            size_hint_y=None,
            height=dp(286),
            padding=dp(16),
            spacing=dp(10),
            radius=[dp(18)],
            elevation=2,
            md_bg_color=get_color_from_hex(PALETTE["primary"]),
        )
        hero_top = MDBoxLayout(orientation="horizontal", adaptive_height=True)
        hero_top.add_widget(
            MDLabel(
                text="Financial Overview",
                bold=True,
                font_style="H6",
                theme_text_color="Custom",
                text_color=(1, 1, 1, 1),
                adaptive_height=True,
            )
        )
        hero_top.add_widget(
            MDLabel(
                text=summary.ref_date,
                font_style="Caption",
                halign="right",
                theme_text_color="Custom",
                text_color=(0.78, 0.86, 0.96, 1),
                adaptive_height=True,
            )
        )
        hero.add_widget(hero_top)

        grid = MDGridLayout(cols=3, spacing=dp(10), adaptive_height=True)
        daily = summary.daily_status
        monthly = summary.monthly_status

        daily_bud_txt = (
            format_currency(daily.configured_budget, sym)
            if daily.status_level != "unconfigured"
            else "Not set"
        )
        daily_rem_txt = (
            format_currency(daily.remaining_budget, sym)
            if daily.status_level != "unconfigured"
            else "—"
        )
        daily_rem_col = "#FF8A80" if daily.remaining_budget < 0 else "#80CBC4"

        monthly_bud_txt = (
            format_currency(monthly.configured_budget, sym)
            if monthly.status_level != "unconfigured"
            else "Not set"
        )
        savings_txt = (
            format_currency(summary.monthly_savings, sym)
            if monthly.status_level != "unconfigured"
            else "—"
        )

        grid.add_widget(self._build_metric_tile("Today's Spend", format_currency(summary.today_spent, sym)))
        grid.add_widget(self._build_metric_tile("Daily Budget", daily_bud_txt))
        grid.add_widget(self._build_metric_tile("Daily Left", daily_rem_txt, daily_rem_col))
        grid.add_widget(self._build_metric_tile("Month Spend", format_currency(monthly.spent_amount, sym)))
        grid.add_widget(self._build_metric_tile("Month Budget", monthly_bud_txt))
        grid.add_widget(self._build_metric_tile("Budget Savings", savings_txt, "#A5D6A7"))
        hero.add_widget(grid)

        hero.add_widget(self._build_progress_row("Daily Budget Utilization", daily, sym))
        hero.add_widget(self._build_progress_row("Monthly Budget Utilization", monthly, sym))
        self.container.add_widget(hero)

        # 2. Quick Actions Row
        actions_grid = MDGridLayout(cols=4, spacing=dp(8), adaptive_height=True)
        actions_grid.add_widget(
            self._build_quick_action(
                "Add Expense", "plus-circle", PALETTE["secondary"], lambda: app.open_add_expense()
            )
        )
        actions_grid.add_widget(
            self._build_quick_action(
                "All Expenses", "format-list-bulleted", PALETTE["primary_light"], lambda: app.switch_tab("expenses")
            )
        )
        actions_grid.add_widget(
            self._build_quick_action(
                "Set Budget", "wallet-plus", PALETTE["warning"], lambda: app.switch_tab("budgets")
            )
        )
        actions_grid.add_widget(
            self._build_quick_action(
                "Analytics", "chart-areaspline", PALETTE["info"], lambda: app.switch_tab("analytics")
            )
        )
        self.container.add_widget(actions_grid)

        # 3. Recent Transactions Section
        sec_hdr = MDBoxLayout(orientation="horizontal", adaptive_height=True)
        sec_hdr.add_widget(
            MDLabel(
                text="Recent Transactions",
                bold=True,
                font_style="Subtitle1",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
            )
        )
        sec_hdr.add_widget(
            MDFlatButton(
                text="View All",
                theme_text_color="Custom",
                text_color=get_color_from_hex(PALETTE["secondary"]),
                on_release=lambda *_args: app.switch_tab("expenses"),
            )
        )
        self.container.add_widget(sec_hdr)

        if not summary.recent_expenses:
            empty_card = MDCard(
                orientation="vertical",
                size_hint_y=None,
                height=dp(120),
                padding=dp(16),
                spacing=dp(8),
                radius=[dp(14)],
                elevation=1,
                md_bg_color=get_color_from_hex(theme["surface"]),
            )
            empty_card.add_widget(
                MDLabel(
                    text="No expenses recorded yet",
                    halign="center",
                    bold=True,
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(theme["text_primary"]),
                    adaptive_height=True,
                )
            )
            empty_card.add_widget(
                MDRaisedButton(
                    text="Record Your First Expense",
                    pos_hint={"center_x": 0.5},
                    md_bg_color=get_color_from_hex(PALETTE["secondary"]),
                    on_release=lambda *_args: app.open_add_expense(),
                )
            )
            self.container.add_widget(empty_card)
        else:
            for exp in summary.recent_expenses:
                self.container.add_widget(
                    ExpenseCard(
                        expense=exp,
                        currency_symbol=sym,
                        dark_mode=self.dark_mode,
                        on_edit=lambda e: app.open_add_expense(e),
                        on_delete=self._confirm_delete,
                    )
                )

    def _confirm_delete(self, expense: Expense) -> None:
        show_confirm_dialog(
            title="Delete Expense?",
            text=f"Remove '{expense.title}' ({format_currency(expense.amount, self.app.currency_symbol)})?",
            confirm_label="Delete",
            on_confirm=lambda: self._do_delete(expense),
        )

    def _do_delete(self, expense: Expense) -> None:
        self.app.expense_service.delete_expense(expense.id)
        show_toast(f"Deleted '{expense.title}'")
        self.app.refresh_all_screens()
