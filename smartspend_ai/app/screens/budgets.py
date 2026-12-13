"""Budgets management screen for Daily, Weekly, Monthly, and Category-wise limits."""

from __future__ import annotations

from typing import Optional

from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView
from kivy.utils import get_color_from_hex
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import MDDialog
from kivymd.uix.label import MDLabel
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.textfield import MDTextField

from app.database.models import BudgetStatus
from app.screens import SmartSpendBaseScreen, show_confirm_dialog, show_toast
from app.utils.constants import PALETTE
from app.utils.validators import ValidationError, format_currency
from app.widgets.budget_card import BudgetProgressCard


class BudgetsScreen(SmartSpendBaseScreen):
    """Configure and monitor daily, weekly, monthly, and category budgets."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.scroll = ScrollView()
        self.container = MDBoxLayout(
            orientation="vertical",
            spacing=dp(12),
            padding=(dp(14), dp(14), dp(14), dp(24)),
            size_hint_y=None,
        )
        self.container.bind(minimum_height=self.container.setter("height"))
        self.scroll.add_widget(self.container)
        self.add_widget(self.scroll)
        self._cat_menu: Optional[MDDropdownMenu] = None

    def refresh(self) -> None:
        self.apply_background()
        self.container.clear_widgets()
        if self.app is None:
            return

        sym = self.app.currency_symbol
        theme = self.theme_colors

        self.container.add_widget(
            MDLabel(
                text="Primary Budgets",
                bold=True,
                font_style="Subtitle1",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
            )
        )

        for label, p_type in (
            ("Daily Budget", "daily"),
            ("Weekly Budget", "weekly"),
            ("Monthly Budget", "monthly"),
        ):
            status = self.app.budget_service.calculate_budget_status(p_type)
            self.container.add_widget(
                BudgetProgressCard(
                    title=label,
                    status=status,
                    currency_symbol=sym,
                    dark_mode=self.dark_mode,
                    on_edit=lambda st, t=label: self._open_edit_budget_dialog(st, t),
                    on_delete=lambda st, t=label: self._confirm_delete_budget(st, t),
                )
            )

        # Category-wise Monthly Budgets Header
        cat_hdr = MDBoxLayout(orientation="horizontal", adaptive_height=True, padding=(0, dp(6), 0, 0))
        cat_hdr.add_widget(
            MDLabel(
                text="Category Monthly Budgets",
                bold=True,
                font_style="Subtitle1",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
            )
        )
        cat_hdr.add_widget(
            MDRaisedButton(
                text="+ Category Budget",
                md_bg_color=get_color_from_hex(PALETTE["secondary"]),
                on_release=lambda *_args: self._open_add_category_budget_dialog(),
            )
        )
        self.container.add_widget(cat_hdr)

        cat_statuses = self.app.budget_service.get_category_budget_statuses()
        if not cat_statuses:
            empty = MDCard(
                orientation="vertical",
                size_hint_y=None,
                height=dp(76),
                padding=dp(14),
                radius=[dp(14)],
                elevation=1,
                md_bg_color=get_color_from_hex(theme["surface"]),
            )
            empty.add_widget(
                MDLabel(
                    text="No category budgets configured yet (e.g., Food ₹4,000/month).",
                    font_style="Caption",
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(theme["text_secondary"]),
                )
            )
            self.container.add_widget(empty)
        else:
            for st in cat_statuses:
                title = f"{st.category_name or 'Category'} (Monthly)"
                self.container.add_widget(
                    BudgetProgressCard(
                        title=title,
                        status=st,
                        currency_symbol=sym,
                        dark_mode=self.dark_mode,
                        on_edit=lambda s, t=title: self._open_edit_budget_dialog(s, t),
                        on_delete=lambda s, t=title: self._confirm_delete_budget(s, t),
                    )
                )

        # Recent Notification History
        self.container.add_widget(
            MDLabel(
                text="Recent Budget Alerts",
                bold=True,
                font_style="Subtitle1",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
                padding=(0, dp(8)),
            )
        )
        history = self.app.notification_service.list_history(limit=8)
        if not history:
            no_alerts = MDCard(
                orientation="vertical",
                size_hint_y=None,
                height=dp(64),
                padding=dp(14),
                radius=[dp(14)],
                elevation=1,
                md_bg_color=get_color_from_hex(theme["surface"]),
            )
            no_alerts.add_widget(
                MDLabel(
                    text="No budget alerts triggered yet.",
                    font_style="Caption",
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(theme["text_secondary"]),
                )
            )
            self.container.add_widget(no_alerts)
        else:
            for rec in history:
                alert_card = MDCard(
                    orientation="vertical",
                    size_hint_y=None,
                    height=dp(84),
                    padding=dp(12),
                    spacing=dp(3),
                    radius=[dp(12)],
                    elevation=1,
                    md_bg_color=get_color_from_hex(theme["surface"]),
                )
                alert_card.add_widget(
                    MDLabel(
                        text=f"{rec.title} ({rec.threshold_pct}%)",
                        bold=True,
                        font_style="Subtitle2",
                        theme_text_color="Custom",
                        text_color=get_color_from_hex(
                            PALETTE["danger"] if rec.threshold_pct >= 100 else PALETTE["warning"]
                        ),
                        adaptive_height=True,
                    )
                )
                alert_card.add_widget(
                    MDLabel(
                        text=rec.message,
                        font_style="Caption",
                        theme_text_color="Custom",
                        text_color=get_color_from_hex(theme["text_primary"]),
                        adaptive_height=True,
                    )
                )
                self.container.add_widget(alert_card)

    def _open_edit_budget_dialog(self, status: BudgetStatus, title: str) -> None:
        current = "" if status.status_level == "unconfigured" else f"{status.configured_budget:g}"
        content = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, height=dp(80))
        amt_field = MDTextField(
            hint_text=f"Budget Amount ({self.app.currency_symbol})",
            text=current,
            input_filter="float",
        )
        content.add_widget(amt_field)

        dlg_holder: list[MDDialog] = []

        def _save(*_args):
            try:
                self.app.budget_service.set_budget(
                    period_type=status.period_type,
                    amount=amt_field.text,
                    category_id=status.category_id,
                )
                self.app.notification_service.evaluate_all_budgets(category_id=status.category_id)
                dlg_holder[0].dismiss()
                show_toast(f"Saved {title}")
                self.app.refresh_all_screens()
            except ValidationError as exc:
                show_toast(str(exc))

        dlg = MDDialog(
            title=f"Configure {title}",
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda *_a: dlg_holder[0].dismiss()),
                MDRaisedButton(
                    text="SAVE",
                    md_bg_color=get_color_from_hex(PALETTE["secondary"]),
                    on_release=_save,
                ),
            ],
        )
        dlg_holder.append(dlg)
        dlg.open()

    def _open_add_category_budget_dialog(self) -> None:
        categories = self.app.expense_service.list_categories()
        if not categories:
            show_toast("No categories available.")
            return
        selected_id = [categories[0].id]

        content = MDBoxLayout(orientation="vertical", spacing=dp(10), size_hint_y=None, height=dp(120))
        cat_btn = MDRaisedButton(
            text=f"Category: {categories[0].name}",
            size_hint_x=1,
            md_bg_color=get_color_from_hex(PALETTE["primary"]),
        )
        amt_field = MDTextField(
            hint_text=f"Monthly Limit ({self.app.currency_symbol})",
            input_filter="float",
        )
        content.add_widget(cat_btn)
        content.add_widget(amt_field)

        def _choose_cat(cid: int, cname: str):
            selected_id[0] = cid
            cat_btn.text = f"Category: {cname}"
            if self._cat_menu:
                self._cat_menu.dismiss()

        def _open_menu(*_args):
            items = [
                {
                    "text": c.name,
                    "viewclass": "OneLineListItem",
                    "on_release": lambda cid=c.id, cname=c.name: _choose_cat(cid, cname),
                }
                for c in categories
            ]
            self._cat_menu = MDDropdownMenu(caller=cat_btn, items=items, width_mult=4)
            self._cat_menu.open()

        cat_btn.bind(on_release=_open_menu)

        dlg_holder: list[MDDialog] = []

        def _save(*_args):
            try:
                self.app.budget_service.set_budget(
                    period_type="category_monthly",
                    amount=amt_field.text,
                    category_id=selected_id[0],
                )
                self.app.notification_service.evaluate_all_budgets(category_id=selected_id[0])
                dlg_holder[0].dismiss()
                show_toast("Category budget saved")
                self.app.refresh_all_screens()
            except ValidationError as exc:
                show_toast(str(exc))

        dlg = MDDialog(
            title="Set Category Monthly Budget",
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda *_a: dlg_holder[0].dismiss()),
                MDRaisedButton(
                    text="SAVE",
                    md_bg_color=get_color_from_hex(PALETTE["secondary"]),
                    on_release=_save,
                ),
            ],
        )
        dlg_holder.append(dlg)
        dlg.open()

    def _confirm_delete_budget(self, status: BudgetStatus, title: str) -> None:
        show_confirm_dialog(
            title=f"Remove {title}?",
            text=f"Clear the configured limit ({format_currency(status.configured_budget, self.app.currency_symbol)})?",
            confirm_label="Remove",
            on_confirm=lambda: self._do_delete_budget(status),
        )

    def _do_delete_budget(self, status: BudgetStatus) -> None:
        self.app.budget_service.delete_budget(status.period_type, category_id=status.category_id)
        show_toast("Budget removed")
        self.app.refresh_all_screens()
