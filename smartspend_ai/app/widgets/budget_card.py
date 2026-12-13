"""Reusable budget progress card widget."""

from __future__ import annotations

from typing import Callable, Optional

from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.progressbar import MDProgressBar

from app.database.models import BudgetStatus
from app.utils.constants import PALETTE
from app.utils.validators import format_currency


def _status_color_hex(status_level: str) -> str:
    return {
        "normal": PALETTE["success"],
        "info": PALETTE["secondary"],
        "warning": PALETTE["warning"],
        "critical": "#E65100",
        "exceeded": PALETTE["danger"],
        "unconfigured": "#78909C",
    }.get(status_level, PALETTE["secondary"])


def _status_badge_text(status: BudgetStatus) -> str:
    if status.status_level == "unconfigured":
        return "Not Configured"
    if status.status_level == "exceeded":
        return f"Exceeded ({status.utilization_pct:.0f}%)"
    if status.status_level == "critical":
        return f"Critical ({status.utilization_pct:.0f}%)"
    if status.status_level == "warning":
        return f"Warning ({status.utilization_pct:.0f}%)"
    return f"On Track ({status.utilization_pct:.0f}%)"


class BudgetProgressCard(MDCard):
    """Displays configured budget, spent, remaining/exceeded, and progress bar."""

    def __init__(
        self,
        title: str,
        status: BudgetStatus,
        currency_symbol: str = "₹",
        dark_mode: bool = False,
        on_edit: Optional[Callable[[BudgetStatus], None]] = None,
        on_delete: Optional[Callable[[BudgetStatus], None]] = None,
        **kwargs,
    ) -> None:
        theme = PALETTE["dark"] if dark_mode else PALETTE["light"]
        accent_hex = _status_color_hex(status.status_level)

        super().__init__(
            orientation="vertical",
            size_hint_y=None,
            height=dp(116),
            padding=(dp(14), dp(10)),
            spacing=dp(6),
            radius=[dp(14)],
            elevation=1,
            md_bg_color=get_color_from_hex(theme["surface"]),
            **kwargs,
        )

        top_row = MDBoxLayout(orientation="horizontal", adaptive_height=True)
        top_row.add_widget(
            MDLabel(
                text=title,
                bold=True,
                font_style="Subtitle1",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
            )
        )
        top_row.add_widget(
            MDLabel(
                text=_status_badge_text(status),
                bold=True,
                font_style="Caption",
                halign="right",
                theme_text_color="Custom",
                text_color=get_color_from_hex(accent_hex),
                adaptive_height=True,
            )
        )
        if on_edit is not None:
            top_row.add_widget(
                MDIconButton(
                    icon="pencil-outline",
                    icon_size=dp(18),
                    size_hint=(None, None),
                    size=(dp(28), dp(28)),
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(PALETTE["secondary"]),
                    on_release=lambda *_args: on_edit(status),
                )
            )
        if on_delete is not None and status.status_level != "unconfigured":
            top_row.add_widget(
                MDIconButton(
                    icon="delete-outline",
                    icon_size=dp(18),
                    size_hint=(None, None),
                    size=(dp(28), dp(28)),
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(PALETTE["danger"]),
                    on_release=lambda *_args: on_delete(status),
                )
            )
        self.add_widget(top_row)

        progress_val = min(100.0, max(0.0, status.utilization_pct)) if status.status_level != "unconfigured" else 0.0
        self.add_widget(
            MDProgressBar(
                value=progress_val,
                color=get_color_from_hex(accent_hex),
                size_hint_y=None,
                height=dp(8),
            )
        )

        bottom_row = MDBoxLayout(orientation="horizontal", adaptive_height=True)
        spent_str = format_currency(status.spent_amount, currency_symbol)
        if status.status_level == "unconfigured":
            left_text = f"Spent: {spent_str}"
            right_text = "Tap edit to set budget"
        else:
            budget_str = format_currency(status.configured_budget, currency_symbol)
            left_text = f"Spent {spent_str} / {budget_str}"
            if status.exceeded_amount > 0:
                right_text = f"Over by {format_currency(status.exceeded_amount, currency_symbol)}"
            else:
                right_text = f"Left: {format_currency(status.remaining_budget, currency_symbol)}"

        bottom_row.add_widget(
            MDLabel(
                text=left_text,
                font_style="Caption",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_secondary"]),
                adaptive_height=True,
            )
        )
        bottom_row.add_widget(
            MDLabel(
                text=right_text,
                bold=True,
                font_style="Caption",
                halign="right",
                theme_text_color="Custom",
                text_color=get_color_from_hex(accent_hex if status.exceeded_amount > 0 else theme["text_primary"]),
                adaptive_height=True,
            )
        )
        self.add_widget(bottom_row)
