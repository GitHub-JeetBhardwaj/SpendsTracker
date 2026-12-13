"""Reusable expense transaction card widget."""

from __future__ import annotations

from typing import Callable, Optional

from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDIcon, MDLabel

from app.database.models import Expense
from app.utils.constants import PALETTE
from app.utils.validators import format_currency


class ExpenseCard(MDCard):
    """Displays a single expense item with category icon, metadata, and edit/delete actions."""

    def __init__(
        self,
        expense: Expense,
        currency_symbol: str = "₹",
        dark_mode: bool = False,
        on_edit: Optional[Callable[[Expense], None]] = None,
        on_delete: Optional[Callable[[Expense], None]] = None,
        show_actions: bool = True,
        **kwargs,
    ) -> None:
        theme = PALETTE["dark"] if dark_mode else PALETTE["light"]
        super().__init__(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(84) if not expense.description else dp(96),
            padding=(dp(12), dp(8)),
            spacing=dp(10),
            radius=[dp(14)],
            elevation=1,
            md_bg_color=get_color_from_hex(theme["surface"]),
            **kwargs,
        )
        self.expense = expense

        # Category badge
        badge = MDBoxLayout(
            size_hint=(None, None),
            size=(dp(42), dp(42)),
            pos_hint={"center_y": 0.5},
            radius=[dp(21)],
            md_bg_color=get_color_from_hex(expense.category_color),
        )
        badge.add_widget(
            MDIcon(
                icon=expense.category_icon or "tag",
                theme_text_color="Custom",
                text_color=(1, 1, 1, 1),
                halign="center",
                pos_hint={"center_y": 0.5},
                font_size=dp(20),
            )
        )
        self.add_widget(badge)

        # Middle details column
        mid = MDBoxLayout(orientation="vertical", spacing=dp(2), pos_hint={"center_y": 0.5})
        mid.add_widget(
            MDLabel(
                text=expense.title,
                bold=True,
                font_style="Subtitle1",
                shorten=True,
                shorten_from="right",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
            )
        )
        meta_parts = [expense.category_name, expense.payment_method, f"{expense.expense_date} {expense.expense_time[:5]}"]
        if expense.source != "manual":
            meta_parts.append(expense.source.upper())
        mid.add_widget(
            MDLabel(
                text=" • ".join(meta_parts),
                font_style="Caption",
                shorten=True,
                shorten_from="right",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_secondary"]),
                adaptive_height=True,
            )
        )
        if expense.description:
            mid.add_widget(
                MDLabel(
                    text=expense.description,
                    font_style="Caption",
                    shorten=True,
                    shorten_from="right",
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(theme["text_secondary"]),
                    adaptive_height=True,
                )
            )
        self.add_widget(mid)

        # Right amount + optional edit/delete buttons
        right = MDBoxLayout(
            orientation="vertical",
            size_hint_x=None,
            width=dp(110) if show_actions else dp(92),
            pos_hint={"center_y": 0.5},
            spacing=dp(2),
        )
        right.add_widget(
            MDLabel(
                text=format_currency(expense.amount, currency_symbol),
                bold=True,
                halign="right",
                font_style="Subtitle1",
                theme_text_color="Custom",
                text_color=get_color_from_hex(PALETTE["danger"] if dark_mode else PALETTE["primary"]),
                adaptive_height=True,
            )
        )
        if show_actions:
            actions = MDBoxLayout(orientation="horizontal", adaptive_height=True, spacing=dp(0))
            actions.add_widget(MDBoxLayout())
            if on_edit is not None:
                edit_btn = MDIconButton(
                    icon="pencil-outline",
                    icon_size=dp(18),
                    size_hint=(None, None),
                    size=(dp(32), dp(32)),
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(PALETTE["secondary"]),
                    on_release=lambda *_args: on_edit(expense),
                )
                actions.add_widget(edit_btn)
            if on_delete is not None:
                del_btn = MDIconButton(
                    icon="delete-outline",
                    icon_size=dp(18),
                    size_hint=(None, None),
                    size=(dp(32), dp(32)),
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(PALETTE["danger"]),
                    on_release=lambda *_args: on_delete(expense),
                )
                actions.add_widget(del_btn)
            right.add_widget(actions)

        self.add_widget(right)
