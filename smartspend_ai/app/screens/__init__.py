"""KivyMD screens package and shared UI base helpers."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDRaisedButton
from kivymd.uix.dialog import MDDialog
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen
from kivymd.uix.snackbar import MDSnackbar

from app.utils.constants import PALETTE


def show_toast(message: str) -> None:
    """Display a non-blocking Material snackbar toast."""
    try:
        MDSnackbar(
            MDLabel(
                text=message,
                theme_text_color="Custom",
                text_color=(1, 1, 1, 1),
            ),
            y=dp(24),
            pos_hint={"center_x": 0.5},
            size_hint_x=0.92,
            md_bg_color=get_color_from_hex(PALETTE["primary"]),
        ).open()
    except Exception:
        pass


def show_confirm_dialog(
    title: str,
    text: str,
    confirm_label: str = "Confirm",
    on_confirm=None,
    danger: bool = True,
) -> MDDialog:
    """Open a clean confirmation dialog."""
    dialog_holder: list[MDDialog] = []

    def _cancel(*_args):
        if dialog_holder:
            dialog_holder[0].dismiss()

    def _confirm(*_args):
        if dialog_holder:
            dialog_holder[0].dismiss()
        if on_confirm is not None:
            on_confirm()

    dlg = MDDialog(
        title=title,
        text=text,
        buttons=[
            MDFlatButton(text="CANCEL", on_release=_cancel),
            MDRaisedButton(
                text=confirm_label.upper(),
                md_bg_color=get_color_from_hex(PALETTE["danger"] if danger else PALETTE["primary"]),
                on_release=_confirm,
            ),
        ],
    )
    dialog_holder.append(dlg)
    dlg.open()
    return dlg


class SmartSpendBaseScreen(MDScreen):
    """Base screen providing convenient access to app services and theme palette."""

    @property
    def app(self):
        return MDApp.get_running_app()

    @property
    def dark_mode(self) -> bool:
        app = self.app
        return bool(app and app.theme_cls.theme_style == "Dark")

    @property
    def theme_colors(self) -> dict[str, str]:
        return PALETTE["dark"] if self.dark_mode else PALETTE["light"]

    def apply_background(self) -> None:
        self.md_bg_color = get_color_from_hex(self.theme_colors["bg"])

    def refresh(self) -> None:
        """Override in subclasses to reload data from SQLite."""
        self.apply_background()
