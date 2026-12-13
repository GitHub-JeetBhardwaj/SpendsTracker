"""Settings screen: currency, budgets, notifications, themes, categories, backup/restore."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView
from kivy.utils import get_color_from_hex
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDFlatButton, MDIconButton, MDRaisedButton
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import MDDialog
from kivymd.uix.label import MDLabel
from kivymd.uix.menu import MDDropdownMenu
from kivymd.uix.selectioncontrol import MDSwitch
from kivymd.uix.textfield import MDTextField

from app.screens import SmartSpendBaseScreen, show_confirm_dialog, show_toast
from app.utils.constants import APP_NAME, APP_VERSION, PALETTE, SUPPORTED_CURRENCIES
from app.utils.validators import ValidationError


class SettingsScreen(SmartSpendBaseScreen):
    """Comprehensive preferences, category management, backup/restore, and app info."""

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
        self._curr_menu: Optional[MDDropdownMenu] = None

    def _section_card(self, title: str) -> MDCard:
        theme = self.theme_colors
        card = MDCard(
            orientation="vertical",
            size_hint_y=None,
            padding=dp(14),
            spacing=dp(10),
            radius=[dp(14)],
            elevation=1,
            md_bg_color=get_color_from_hex(theme["surface"]),
        )
        card.bind(minimum_height=card.setter("height"))
        card.add_widget(
            MDLabel(
                text=title,
                bold=True,
                font_style="Subtitle1",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                adaptive_height=True,
            )
        )
        return card

    def _switch_row(self, label: str, active: bool, on_change) -> MDBoxLayout:
        theme = self.theme_colors
        row = MDBoxLayout(orientation="horizontal", adaptive_height=True, spacing=dp(8))
        row.add_widget(
            MDLabel(
                text=label,
                font_style="Body2",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_primary"]),
                pos_hint={"center_y": 0.5},
                adaptive_height=True,
            )
        )
        sw = MDSwitch()
        sw.active = active
        sw.bind(active=lambda _inst, val: on_change(bool(val)))
        row.add_widget(sw)
        return row

    def refresh(self) -> None:
        self.apply_background()
        self.container.clear_widgets()
        if self.app is None:
            return

        theme = self.theme_colors
        settings = self.app.settings_service
        code, sym = settings.get_currency()

        # 1. Appearance & Currency
        pref_card = self._section_card("Appearance & Currency")
        pref_card.add_widget(
            self._switch_row(
                "Dark Mode",
                settings.get_theme_mode() == "Dark",
                self._toggle_theme,
            )
        )
        curr_btn = MDRaisedButton(
            text=f"Currency: {code} ({sym})",
            size_hint_x=1,
            md_bg_color=get_color_from_hex(PALETTE["primary"]),
        )
        curr_btn.bind(on_release=lambda *_a: self._open_currency_menu(curr_btn))
        pref_card.add_widget(curr_btn)
        self.container.add_widget(pref_card)

        # 2. Quick Budget Configuration
        bud_card = self._section_card("Quick Budget Configuration")
        for p_type, lbl in (("daily", "Daily Budget"), ("weekly", "Weekly Budget"), ("monthly", "Monthly Budget")):
            b = self.app.budget_service.get_budget(p_type)
            val_txt = f"{sym}{b.amount:g}" if b else "Not Set"
            row = MDBoxLayout(orientation="horizontal", adaptive_height=True, spacing=dp(8))
            row.add_widget(
                MDLabel(
                    text=f"{lbl}: {val_txt}",
                    font_style="Body2",
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(theme["text_primary"]),
                    pos_hint={"center_y": 0.5},
                    adaptive_height=True,
                )
            )
            row.add_widget(
                MDRaisedButton(
                    text="Edit",
                    md_bg_color=get_color_from_hex(PALETTE["secondary"]),
                    on_release=lambda *_a, pt=p_type, t=lbl: self._edit_quick_budget(pt, t),
                )
            )
            bud_card.add_widget(row)
        self.container.add_widget(bud_card)

        # 3. Notification Preferences
        notif_card = self._section_card("Notification Preferences")
        notif_card.add_widget(
            self._switch_row(
                "Enable Budget Alerts",
                settings.get_bool("notifications_enabled", True),
                lambda val: self._set_setting_bool("notifications_enabled", val),
            )
        )
        notif_card.add_widget(
            self._switch_row(
                "Daily Budget Alerts",
                settings.get_bool("notify_daily", True),
                lambda val: self._set_setting_bool("notify_daily", val),
            )
        )
        notif_card.add_widget(
            self._switch_row(
                "Weekly Budget Alerts",
                settings.get_bool("notify_weekly", True),
                lambda val: self._set_setting_bool("notify_weekly", val),
            )
        )
        notif_card.add_widget(
            self._switch_row(
                "Monthly Budget Alerts",
                settings.get_bool("notify_monthly", True),
                lambda val: self._set_setting_bool("notify_monthly", val),
            )
        )
        notif_card.add_widget(
            self._switch_row(
                "Category Budget Alerts",
                settings.get_bool("notify_category", True),
                lambda val: self._set_setting_bool("notify_category", val),
            )
        )
        notif_card.add_widget(
            self._switch_row(
                "Evening Spending Reminder (21:00)",
                settings.get_bool("daily_reminder_enabled", True),
                lambda val: self._set_setting_bool("daily_reminder_enabled", val),
            )
        )

        thresholds_str = ", ".join(str(t) for t in settings.get_notification_thresholds())
        thresh_row = MDBoxLayout(orientation="horizontal", adaptive_height=True, spacing=dp(8))
        thresh_field = MDTextField(
            hint_text="Thresholds % (comma-separated)",
            text=thresholds_str,
            size_hint_x=0.72,
        )
        thresh_btn = MDRaisedButton(
            text="Save",
            size_hint_x=0.28,
            md_bg_color=get_color_from_hex(PALETTE["secondary"]),
            on_release=lambda *_a: self._save_thresholds(thresh_field.text),
        )
        thresh_row.add_widget(thresh_field)
        thresh_row.add_widget(thresh_btn)
        notif_card.add_widget(thresh_row)
        self.container.add_widget(notif_card)

        # 4. Category Management
        cat_card = self._section_card("Category Management")
        cat_hdr = MDBoxLayout(orientation="horizontal", adaptive_height=True)
        cat_hdr.add_widget(
            MDLabel(
                text="Default & custom categories",
                font_style="Caption",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_secondary"]),
                pos_hint={"center_y": 0.5},
                adaptive_height=True,
            )
        )
        cat_hdr.add_widget(
            MDRaisedButton(
                text="+ New Category",
                md_bg_color=get_color_from_hex(PALETTE["secondary"]),
                on_release=lambda *_a: self._open_category_dialog(),
            )
        )
        cat_card.add_widget(cat_hdr)

        for cat in self.app.expense_service.list_categories():
            row = MDBoxLayout(orientation="horizontal", adaptive_height=True, spacing=dp(6))
            badge_lbl = f"{cat.name} {'(Default)' if cat.is_default else '(Custom)'}"
            row.add_widget(
                MDLabel(
                    text=badge_lbl,
                    font_style="Body2",
                    theme_text_color="Custom",
                    text_color=get_color_from_hex(theme["text_primary"]),
                    pos_hint={"center_y": 0.5},
                    adaptive_height=True,
                )
            )
            if not cat.is_default:
                row.add_widget(
                    MDIconButton(
                        icon="pencil-outline",
                        icon_size=dp(18),
                        on_release=lambda *_a, c=cat: self._open_category_dialog(c),
                    )
                )
                row.add_widget(
                    MDIconButton(
                        icon="delete-outline",
                        icon_size=dp(18),
                        theme_text_color="Custom",
                        text_color=get_color_from_hex(PALETTE["danger"]),
                        on_release=lambda *_a, c=cat: self._confirm_delete_category(c),
                    )
                )
            cat_card.add_widget(row)
        self.container.add_widget(cat_card)

        # 5. Data Export, Backup & Restore
        data_card = self._section_card("Data Export, Backup & Restore")
        export_dir = self.app.get_export_directory()
        data_card.add_widget(
            MDLabel(
                text=f"Storage folder: {export_dir}",
                font_style="Caption",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_secondary"]),
                adaptive_height=True,
            )
        )
        btn_row = MDBoxLayout(orientation="horizontal", spacing=dp(8), adaptive_height=True)
        btn_row.add_widget(
            MDRaisedButton(
                text="Export CSV",
                size_hint_x=0.33,
                md_bg_color=get_color_from_hex(PALETTE["primary"]),
                on_release=lambda *_a: self._export_all_csv(),
            )
        )
        btn_row.add_widget(
            MDRaisedButton(
                text="Backup JSON",
                size_hint_x=0.33,
                md_bg_color=get_color_from_hex(PALETTE["secondary"]),
                on_release=lambda *_a: self._backup_json(),
            )
        )
        btn_row.add_widget(
            MDRaisedButton(
                text="Restore",
                size_hint_x=0.34,
                md_bg_color=get_color_from_hex(PALETTE["warning"]),
                on_release=lambda *_a: self._open_restore_dialog(),
            )
        )
        data_card.add_widget(btn_row)
        self.container.add_widget(data_card)

        # 6. Application Info
        info_card = self._section_card("Application Information")
        info_card.add_widget(
            MDLabel(
                text=(
                    f"{APP_NAME} v{APP_VERSION}\n"
                    "Offline-first SQLite architecture • Real-time budget monitoring\n"
                    "Future-ready transaction ingestion pipeline for SMS & UPI alerts."
                ),
                font_style="Caption",
                theme_text_color="Custom",
                text_color=get_color_from_hex(theme["text_secondary"]),
                adaptive_height=True,
            )
        )
        self.container.add_widget(info_card)

    def _toggle_theme(self, dark: bool) -> None:
        new_mode = "Dark" if dark else "Light"
        self.app.settings_service.set_theme_mode(new_mode)
        self.app.apply_theme_mode(new_mode)

    def _set_setting_bool(self, key: str, value: bool) -> None:
        self.app.settings_service.set_bool(key, value)

    def _open_currency_menu(self, caller) -> None:
        items = [
            {
                "text": f"{code} ({sym})",
                "viewclass": "OneLineListItem",
                "on_release": lambda c=code: self._select_currency(c),
            }
            for code, sym in SUPPORTED_CURRENCIES.items()
        ]
        self._curr_menu = MDDropdownMenu(caller=caller, items=items, width_mult=4)
        self._curr_menu.open()

    def _select_currency(self, code: str) -> None:
        if self._curr_menu:
            self._curr_menu.dismiss()
        self.app.settings_service.set_currency(code)
        show_toast(f"Currency updated to {code}")
        self.app.refresh_all_screens()

    def _edit_quick_budget(self, period_type: str, label: str) -> None:
        existing = self.app.budget_service.get_budget(period_type)
        content = MDBoxLayout(orientation="vertical", size_hint_y=None, height=dp(72))
        amt_f = MDTextField(
            hint_text=f"{label} ({self.app.currency_symbol})",
            text=f"{existing.amount:g}" if existing else "",
            input_filter="float",
        )
        content.add_widget(amt_f)

        dlg_holder: list[MDDialog] = []

        def _save(*_a):
            try:
                self.app.budget_service.set_budget(period_type, amt_f.text)
                self.app.notification_service.evaluate_all_budgets()
                dlg_holder[0].dismiss()
                show_toast(f"{label} updated")
                self.app.refresh_all_screens()
            except ValidationError as exc:
                show_toast(str(exc))

        dlg = MDDialog(
            title=f"Set {label}",
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda *_a: dlg_holder[0].dismiss()),
                MDRaisedButton(text="SAVE", on_release=_save),
            ],
        )
        dlg_holder.append(dlg)
        dlg.open()

    def _save_thresholds(self, raw_text: str) -> None:
        try:
            parts = [p.strip() for p in raw_text.split(",") if p.strip()]
            saved = self.app.settings_service.set_notification_thresholds(parts)
            show_toast(f"Saved thresholds: {saved}")
        except ValidationError as exc:
            show_toast(str(exc))

    def _open_category_dialog(self, category=None) -> None:
        content = MDBoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None, height=dp(120))
        name_f = MDTextField(hint_text="Category Name", text=category.name if category else "")
        color_f = MDTextField(
            hint_text="Hex Color (e.g. #00897B)",
            text=category.color_hex if category else "#00897B",
        )
        content.add_widget(name_f)
        content.add_widget(color_f)

        dlg_holder: list[MDDialog] = []

        def _save(*_a):
            try:
                if category is None:
                    self.app.expense_service.create_category(name_f.text, color_hex=color_f.text)
                    show_toast("Custom category created")
                else:
                    self.app.expense_service.update_category(
                        category.id, name=name_f.text, color_hex=color_f.text
                    )
                    show_toast("Category updated")
                dlg_holder[0].dismiss()
                self.app.refresh_all_screens()
            except ValidationError as exc:
                show_toast(str(exc))

        dlg = MDDialog(
            title="Edit Category" if category else "Create Custom Category",
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda *_a: dlg_holder[0].dismiss()),
                MDRaisedButton(text="SAVE", on_release=_save),
            ],
        )
        dlg_holder.append(dlg)
        dlg.open()

    def _confirm_delete_category(self, category) -> None:
        show_confirm_dialog(
            title=f"Delete '{category.name}'?",
            text="Any expenses in this category will be safely reassigned to 'Other'.",
            confirm_label="Delete",
            on_confirm=lambda: self._do_delete_category(category.id),
        )

    def _do_delete_category(self, cat_id: int) -> None:
        try:
            self.app.expense_service.delete_category(cat_id, reassign_to_other=True)
            show_toast("Category deleted")
            self.app.refresh_all_screens()
        except ValidationError as exc:
            show_toast(str(exc))

    def _export_all_csv(self) -> None:
        try:
            out_dir = Path(self.app.get_export_directory())
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = self.app.analytics_service.export_expenses_csv(out_dir / f"smartspend_all_{stamp}.csv")
            show_toast(f"Exported CSV: {path.name}")
        except Exception as exc:
            show_toast(f"Export error: {exc}")

    def _backup_json(self) -> None:
        try:
            out_dir = Path(self.app.get_export_directory())
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = self.app.backup_service.export_json_backup(out_dir / f"smartspend_backup_{stamp}.json")
            show_toast(f"Backup saved: {path.name}")
        except Exception as exc:
            show_toast(f"Backup error: {exc}")

    def _open_restore_dialog(self) -> None:
        out_dir = Path(self.app.get_export_directory())
        backups = sorted(out_dir.glob("smartspend_backup_*.json"), reverse=True)
        default_path = str(backups[0]) if backups else str(out_dir / "smartspend_backup.json")

        content = MDBoxLayout(orientation="vertical", size_hint_y=None, height=dp(80))
        path_f = MDTextField(hint_text="JSON Backup Path", text=default_path)
        content.add_widget(path_f)

        dlg_holder: list[MDDialog] = []

        def _restore(*_a):
            try:
                counts = self.app.backup_service.restore_json_backup(path_f.text.strip())
                dlg_holder[0].dismiss()
                show_toast(f"Restored {counts['expenses']} expenses & {counts['budgets']} budgets")
                self.app.apply_theme_mode(self.app.settings_service.get_theme_mode())
                self.app.refresh_all_screens()
            except ValidationError as exc:
                show_toast(str(exc))

        dlg = MDDialog(
            title="Restore Backup",
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda *_a: dlg_holder[0].dismiss()),
                MDRaisedButton(
                    text="RESTORE",
                    md_bg_color=get_color_from_hex(PALETTE["warning"]),
                    on_release=_restore,
                ),
            ],
        )
        dlg_holder.append(dlg)
        dlg.open()
