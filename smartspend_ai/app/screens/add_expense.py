"""Add / Edit Expense screen with full field validation and Material pickers."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView
from kivy.utils import get_color_from_hex
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.pickers import MDDatePicker, MDTimePicker
from kivymd.uix.textfield import MDTextField
from kivymd.uix.toolbar import MDTopAppBar

from app.database.models import Expense
from app.screens import SmartSpendBaseScreen, show_toast
from app.utils.constants import PALETTE, PAYMENT_METHODS
from app.utils.validators import ValidationError


class AddExpenseScreen(SmartSpendBaseScreen):
    """Form screen for adding a new expense or editing an existing one."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.editing_expense: Optional[Expense] = None
        self.selected_category_id: Optional[int] = None
        self.selected_payment_method: str = "UPI"
        self._cat_menu: Optional[MDDropdownMenu] = None
        self._pay_menu: Optional[MDDropdownMenu] = None

        root = MDBoxLayout(orientation="vertical")

        self.toolbar = MDTopAppBar(
            title="Add Expense",
            md_bg_color=get_color_from_hex(PALETTE["primary"]),
            specific_text_color=(1, 1, 1, 1),
            left_action_items=[["arrow-left", lambda *_args: self._go_back()]],
        )
        root.add_widget(self.toolbar)

        scroll = ScrollView()
        form_wrap = MDBoxLayout(
            orientation="vertical",
            padding=dp(16),
            spacing=dp(12),
            size_hint_y=None,
        )
        form_wrap.bind(minimum_height=form_wrap.setter("height"))

        self.form_card = MDCard(
            orientation="vertical",
            padding=dp(16),
            spacing=dp(12),
            radius=[dp(16)],
            elevation=1,
            size_hint_y=None,
        )
        self.form_card.bind(minimum_height=self.form_card.setter("height"))

        self.title_field = MDTextField(
            hint_text="Expense Title *",
            helper_text="e.g., Lunch, Metro Ticket, Groceries",
            helper_text_mode="on_focus",
            max_text_length=120,
        )
        self.amount_field = MDTextField(
            hint_text="Amount *",
            input_filter="float",
            helper_text="Enter a positive numeric amount",
            helper_text_mode="on_focus",
        )

        # Category selector row
        cat_row = MDBoxLayout(orientation="horizontal", spacing=dp(8), adaptive_height=True)
        self.category_btn = MDRaisedButton(
            text="Category: Food",
            size_hint_x=1,
            md_bg_color=get_color_from_hex(PALETTE["secondary"]),
            on_release=lambda *_args: self._open_category_menu(),
        )
        cat_row.add_widget(self.category_btn)

        # Date + Time row with Material pickers
        dt_row = MDBoxLayout(orientation="horizontal", spacing=dp(10), adaptive_height=True)
        self.date_field = MDTextField(
            hint_text="Date (YYYY-MM-DD) *",
            size_hint_x=0.62,
        )
        self.date_pick_btn = MDFlatButton(
            text="Pick Date",
            size_hint_x=0.38,
            on_release=lambda *_args: self._open_date_picker(),
        )
        dt_row.add_widget(self.date_field)
        dt_row.add_widget(self.date_pick_btn)

        tm_row = MDBoxLayout(orientation="horizontal", spacing=dp(10), adaptive_height=True)
        self.time_field = MDTextField(
            hint_text="Time (HH:MM) *",
            size_hint_x=0.62,
        )
        self.time_pick_btn = MDFlatButton(
            text="Pick Time",
            size_hint_x=0.38,
            on_release=lambda *_args: self._open_time_picker(),
        )
        tm_row.add_widget(self.time_field)
        tm_row.add_widget(self.time_pick_btn)

        self.payment_btn = MDRaisedButton(
            text="Payment: UPI",
            size_hint_x=1,
            md_bg_color=get_color_from_hex(PALETTE["primary_light"]),
            on_release=lambda *_args: self._open_payment_menu(),
        )

        self.description_field = MDTextField(
            hint_text="Description (Optional)",
            multiline=True,
            max_text_length=500,
        )

        self.error_label = MDLabel(
            text="",
            theme_text_color="Custom",
            text_color=get_color_from_hex(PALETTE["danger"]),
            font_style="Caption",
            adaptive_height=True,
        )

        btn_row = MDBoxLayout(orientation="horizontal", spacing=dp(12), adaptive_height=True)
        btn_row.add_widget(
            MDFlatButton(
                text="CANCEL",
                size_hint_x=0.4,
                on_release=lambda *_args: self._go_back(),
            )
        )
        self.save_btn = MDRaisedButton(
            text="SAVE EXPENSE",
            size_hint_x=0.6,
            md_bg_color=get_color_from_hex(PALETTE["secondary"]),
            on_release=lambda *_args: self._save(),
        )
        btn_row.add_widget(self.save_btn)

        for widget in (
            self.title_field,
            self.amount_field,
            cat_row,
            dt_row,
            tm_row,
            self.payment_btn,
            self.description_field,
            self.error_label,
            btn_row,
        ):
            self.form_card.add_widget(widget)

        form_wrap.add_widget(self.form_card)
        scroll.add_widget(form_wrap)
        root.add_widget(scroll)
        self.add_widget(root)

    def load_expense(self, expense: Optional[Expense] = None) -> None:
        self.apply_background()
        self.form_card.md_bg_color = get_color_from_hex(self.theme_colors["surface"])
        self.editing_expense = expense
        self.error_label.text = ""

        categories = self.app.expense_service.list_categories()
        if expense is None:
            self.toolbar.title = "Add Expense"
            self.save_btn.text = "SAVE EXPENSE"
            self.title_field.text = ""
            self.amount_field.text = ""
            now = datetime.now()
            self.date_field.text = now.date().isoformat()
            self.time_field.text = now.strftime("%H:%M")
            self.description_field.text = ""
            default_cat = categories[0] if categories else None
            if default_cat:
                self.selected_category_id = default_cat.id
                self.category_btn.text = f"Category: {default_cat.name}"
            self.selected_payment_method = "UPI"
            self.payment_btn.text = "Payment: UPI"
        else:
            self.toolbar.title = "Edit Expense"
            self.save_btn.text = "UPDATE EXPENSE"
            self.title_field.text = expense.title
            self.amount_field.text = f"{expense.amount:g}"
            self.date_field.text = expense.expense_date
            self.time_field.text = expense.expense_time[:5]
            self.description_field.text = expense.description
            self.selected_category_id = expense.category_id
            self.category_btn.text = f"Category: {expense.category_name}"
            self.selected_payment_method = expense.payment_method
            self.payment_btn.text = f"Payment: {expense.payment_method}"

    def _open_category_menu(self) -> None:
        categories = self.app.expense_service.list_categories()
        items = [
            {
                "text": cat.name,
                "viewclass": "OneLineListItem",
                "on_release": lambda c=cat: self._select_category(c.id, c.name),
            }
            for cat in categories
        ]
        self._cat_menu = MDDropdownMenu(caller=self.category_btn, items=items, width_mult=4)
        self._cat_menu.open()

    def _select_category(self, cat_id: int, name: str) -> None:
        self.selected_category_id = cat_id
        self.category_btn.text = f"Category: {name}"
        if self._cat_menu:
            self._cat_menu.dismiss()

    def _open_payment_menu(self) -> None:
        items = [
            {
                "text": pm,
                "viewclass": "OneLineListItem",
                "on_release": lambda m=pm: self._select_payment(m),
            }
            for pm in PAYMENT_METHODS
        ]
        self._pay_menu = MDDropdownMenu(caller=self.payment_btn, items=items, width_mult=4)
        self._pay_menu.open()

    def _select_payment(self, method: str) -> None:
        self.selected_payment_method = method
        self.payment_btn.text = f"Payment: {method}"
        if self._pay_menu:
            self._pay_menu.dismiss()

    def _open_date_picker(self) -> None:
        try:
            current = datetime.strptime(self.date_field.text.strip(), "%Y-%m-%d").date()
            picker = MDDatePicker(year=current.year, month=current.month, day=current.day)
        except Exception:
            picker = MDDatePicker()
        picker.bind(on_save=lambda _inst, val, _rng: setattr(self.date_field, "text", val.isoformat()))
        picker.open()

    def _open_time_picker(self) -> None:
        picker = MDTimePicker()
        try:
            tm = datetime.strptime(self.time_field.text.strip(), "%H:%M").time()
            picker.set_time(tm)
        except Exception:
            pass
        picker.bind(on_save=lambda _inst, val: setattr(self.time_field, "text", val.strftime("%H:%M")))
        picker.open()

    def _save(self) -> None:
        self.error_label.text = ""
        try:
            if self.editing_expense is None:
                self.app.expense_service.add_expense(
                    title=self.title_field.text,
                    amount=self.amount_field.text,
                    category_id=self.selected_category_id,
                    expense_date=self.date_field.text,
                    expense_time=self.time_field.text,
                    payment_method=self.selected_payment_method,
                    description=self.description_field.text,
                )
                show_toast("Expense added successfully")
            else:
                self.app.expense_service.update_expense(
                    expense_id=self.editing_expense.id,
                    title=self.title_field.text,
                    amount=self.amount_field.text,
                    category_id=self.selected_category_id,
                    expense_date=self.date_field.text,
                    expense_time=self.time_field.text,
                    payment_method=self.selected_payment_method,
                    description=self.description_field.text,
                )
                show_toast("Expense updated successfully")

            self.app.refresh_all_screens()
            self._go_back()
        except ValidationError as exc:
            self.error_label.text = str(exc)
        except Exception as exc:
            self.error_label.text = f"Could not save expense: {exc}"

    def _go_back(self) -> None:
        self.app.close_add_expense()
