"""Expense history screen with search, category/date filters, sorting, and CRUD."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView
from kivy.utils import get_color_from_hex
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDFloatingActionButton, MDRaisedButton
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import MDDialog
from kivymd.uix.floatlayout import MDFloatLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.textfield import MDTextField

from app.database.models import Expense
from app.screens import SmartSpendBaseScreen, show_confirm_dialog, show_toast
from app.utils.constants import PALETTE
from app.utils.date_utils import get_monthly_bounds, get_weekly_bounds
from app.utils.validators import format_currency, validate_date
from app.widgets.expense_card import ExpenseCard


class ExpensesScreen(SmartSpendBaseScreen):
    """Full expense history screen with search, filter, sort, edit, and delete."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.selected_category_id: Optional[int] = None
        self.selected_category_label: str = "All Categories"
        self.date_mode: str = "all"  # all | today | week | month | custom
        self.custom_start: Optional[str] = None
        self.custom_end: Optional[str] = None
        self.sort_by: str = "date_desc"

        self._cat_menu: Optional[MDDropdownMenu] = None
        self._date_menu: Optional[MDDropdownMenu] = None
        self._sort_menu: Optional[MDDropdownMenu] = None

        root_float = MDFloatLayout()
        main_box = MDBoxLayout(orientation="vertical", padding=(dp(12), dp(10)), spacing=dp(8))

        # Search bar
        self.search_field = MDTextField(
            hint_text="Search title, description, category, payment...",
            mode="rectangle",
            size_hint_y=None,
            height=dp(48),
        )
        self.search_field.bind(text=lambda *_args: self.refresh_list_only())
        main_box.add_widget(self.search_field)

        # Filter + Sort controls row
        controls = MDBoxLayout(orientation="horizontal", spacing=dp(6), adaptive_height=True)
        self.cat_btn = MDRaisedButton(
            text="All Categories",
            size_hint_x=0.36,
            md_bg_color=get_color_from_hex(PALETTE["primary"]),
            on_release=lambda *_args: self._open_cat_menu(),
        )
        self.date_btn = MDRaisedButton(
            text="Period: All",
            size_hint_x=0.32,
            md_bg_color=get_color_from_hex(PALETTE["secondary"]),
            on_release=lambda *_args: self._open_date_menu(),
        )
        self.sort_btn = MDRaisedButton(
            text="Sort: Newest",
            size_hint_x=0.32,
            md_bg_color=get_color_from_hex(PALETTE["primary_light"]),
            on_release=lambda *_args: self._open_sort_menu(),
        )
        controls.add_widget(self.cat_btn)
        controls.add_widget(self.date_btn)
        controls.add_widget(self.sort_btn)
        main_box.add_widget(controls)

        self.summary_label = MDLabel(
            text="0 transactions",
            font_style="Caption",
            adaptive_height=True,
        )
        main_box.add_widget(self.summary_label)

        self.scroll = ScrollView()
        self.list_container = MDBoxLayout(
            orientation="vertical",
            spacing=dp(8),
            padding=(0, 0, 0, dp(72)),
            size_hint_y=None,
        )
        self.list_container.bind(minimum_height=self.list_container.setter("height"))
        self.scroll.add_widget(self.list_container)
        main_box.add_widget(self.scroll)

        root_float.add_widget(main_box)

        fab = MDFloatingActionButton(
            icon="plus",
            md_bg_color=get_color_from_hex(PALETTE["secondary"]),
            pos_hint={"right": 0.95, "y": 0.03},
            on_release=lambda *_args: self.app.open_add_expense(),
        )
        root_float.add_widget(fab)
        self.add_widget(root_float)

    def _resolve_date_range(self) -> tuple[Optional[str], Optional[str]]:
        today = date.today()
        if self.date_mode == "today":
            s = today.isoformat()
            return s, s
        if self.date_mode == "week":
            wb = get_weekly_bounds(today, week_start=self.app.settings_service.get_week_start_day())
            return wb.start_str, wb.end_str
        if self.date_mode == "month":
            mb = get_monthly_bounds(today)
            return mb.start_str, mb.end_str
        if self.date_mode == "custom":
            return self.custom_start, self.custom_end
        return None, None

    def refresh(self) -> None:
        self.apply_background()
        self.summary_label.theme_text_color = "Custom"
        self.summary_label.text_color = get_color_from_hex(self.theme_colors["text_secondary"])
        self.refresh_list_only()

    def refresh_list_only(self) -> None:
        self.list_container.clear_widgets()
        if self.app is None:
            return
        start_d, end_d = self._resolve_date_range()
        items = self.app.expense_service.list_expenses(
            search_query=self.search_field.text,
            category_id=self.selected_category_id,
            start_date=start_d,
            end_date=end_d,
            sort_by=self.sort_by,
        )
        sym = self.app.currency_symbol
        total = sum(e.amount for e in items)
        self.summary_label.text = f"{len(items)} transaction(s) • Total: {format_currency(total, sym)}"

        if not items:
            card = MDCard(
                orientation="vertical",
                size_hint_y=None,
                height=dp(96),
                padding=dp(16),
                radius=[dp(14)],
                elevation=1,
                md_bg_color=get_color_from_hex(self.theme_colors["surface"]),
            )
            card.add_widget(
                MDLabel(
                    text="No matching expenses found.",
                    halign="center",
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(self.theme_colors["text_secondary"]),
                )
            )
            self.list_container.add_widget(card)
            return

        for exp in items:
            self.list_container.add_widget(
                ExpenseCard(
                    expense=exp,
                    currency_symbol=sym,
                    dark_mode=self.dark_mode,
                    on_edit=lambda e: self.app.open_add_expense(e),
                    on_delete=self._confirm_delete,
                )
            )

    def _open_cat_menu(self) -> None:
        categories = self.app.expense_service.list_categories()
        items = [
            {
                "text": "All Categories",
                "viewclass": "OneLineListItem",
                "on_release": lambda: self._set_category(None, "All Categories"),
            }
        ]
        for c in categories:
            items.append(
                {
                    "text": c.name,
                    "viewclass": "OneLineListItem",
                    "on_release": lambda cid=c.id, cname=c.name: self._set_category(cid, cname),
                }
            )
        self._cat_menu = MDDropdownMenu(caller=self.cat_btn, items=items, width_mult=4)
        self._cat_menu.open()

    def _set_category(self, cat_id: Optional[int], label: str) -> None:
        self.selected_category_id = cat_id
        self.selected_category_label = label
        self.cat_btn.text = label[:14]
        if self._cat_menu:
            self._cat_menu.dismiss()
        self.refresh_list_only()

    def _open_date_menu(self) -> None:
        options = [
            ("all", "Period: All"),
            ("today", "Period: Today"),
            ("week", "Period: Week"),
            ("month", "Period: Month"),
            ("custom", "Custom Range..."),
        ]
        items = [
            {
                "text": lbl,
                "viewclass": "OneLineListItem",
                "on_release": lambda m=mode, t=lbl: self._set_date_mode(m, t),
            }
            for mode, lbl in options
        ]
        self._date_menu = MDDropdownMenu(caller=self.date_btn, items=items, width_mult=4)
        self._date_menu.open()

    def _set_date_mode(self, mode: str, label: str) -> None:
        if self._date_menu:
            self._date_menu.dismiss()
        if mode == "custom":
            self._open_custom_date_dialog()
            return
        self.date_mode = mode
        self.date_btn.text = label
        self.refresh_list_only()

    def _open_custom_date_dialog(self) -> None:
        today = date.today()
        content = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, height=dp(120))
        start_f = MDTextField(
            hint_text="Start Date (YYYY-MM-DD)",
            text=self.custom_start or (today - timedelta(days=30)).isoformat(),
        )
        end_f = MDTextField(
            hint_text="End Date (YYYY-MM-DD)",
            text=self.custom_end or today.isoformat(),
        )
        content.add_widget(start_f)
        content.add_widget(end_f)

        dlg_holder: list[MDDialog] = []

        def _apply(*_args):
            try:
                s = validate_date(start_f.text)
                e = validate_date(end_f.text)
                if s > e:
                    show_toast("Start date cannot be after end date.")
                    return
                self.custom_start = s
                self.custom_end = e
                self.date_mode = "custom"
                self.date_btn.text = f"{s[5:]}..{e[5:]}"
                dlg_holder[0].dismiss()
                self.refresh_list_only()
            except Exception as exc:
                show_toast(str(exc))

        dlg = MDDialog(
            title="Custom Date Filter",
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda *_a: dlg_holder[0].dismiss()),
                MDRaisedButton(text="APPLY", on_release=_apply),
            ],
        )
        dlg_holder.append(dlg)
        dlg.open()

    def _open_sort_menu(self) -> None:
        options = [
            ("date_desc", "Sort: Newest"),
            ("date_asc", "Sort: Oldest"),
            ("amount_desc", "Sort: High ₹"),
            ("amount_asc", "Sort: Low ₹"),
        ]
        items = [
            {
                "text": lbl,
                "viewclass": "OneLineListItem",
                "on_release": lambda k=key, t=lbl: self._set_sort(k, t),
            }
            for key, lbl in options
        ]
        self._sort_menu = MDDropdownMenu(caller=self.sort_btn, items=items, width_mult=4)
        self._sort_menu.open()

    def _set_sort(self, key: str, label: str) -> None:
        self.sort_by = key
        self.sort_btn.text = label
        if self._sort_menu:
            self._sort_menu.dismiss()
        self.refresh_list_only()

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
