"""Persistent user settings service."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from app.database.db_manager import DatabaseManager
from app.utils.constants import DEFAULT_SETTINGS, SUPPORTED_CURRENCIES
from app.utils.validators import ValidationError, validate_thresholds


class SettingsService:
    """Manages persistent application preferences in `user_settings`."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get(self, key: str, default: Optional[str] = None) -> str:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT value FROM user_settings WHERE key = ?",
                (key,),
            ).fetchone()
            if row is not None:
                return str(row["value"])
        if default is not None:
            return default
        return DEFAULT_SETTINGS.get(key, "")

    def set(self, key: str, value: str) -> None:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO user_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, str(value), now),
            )

    def get_all(self) -> dict[str, str]:
        result = dict(DEFAULT_SETTINGS)
        with self.db.connection() as conn:
            rows = conn.execute("SELECT key, value FROM user_settings").fetchall()
            for row in rows:
                result[str(row["key"])] = str(row["value"])
        return result

    def get_bool(self, key: str, default: bool = True) -> bool:
        val = self.get(key, "true" if default else "false").strip().lower()
        return val in ("1", "true", "yes", "on")

    def set_bool(self, key: str, enabled: bool) -> None:
        self.set(key, "true" if enabled else "false")

    def get_currency(self) -> tuple[str, str]:
        code = self.get("currency_code", "INR")
        symbol = self.get("currency_symbol", SUPPORTED_CURRENCIES.get(code, "₹"))
        return code, symbol

    def set_currency(self, code: str) -> tuple[str, str]:
        normalized = code.strip().upper()
        if normalized not in SUPPORTED_CURRENCIES:
            raise ValidationError(f"Unsupported currency code: {code}")
        symbol = SUPPORTED_CURRENCIES[normalized]
        self.set("currency_code", normalized)
        self.set("currency_symbol", symbol)
        return normalized, symbol

    def get_theme_mode(self) -> str:
        mode = self.get("theme_mode", "Light")
        return "Dark" if mode.lower() == "dark" else "Light"

    def set_theme_mode(self, mode: str) -> str:
        normalized = "Dark" if mode.strip().lower() == "dark" else "Light"
        self.set("theme_mode", normalized)
        return normalized

    def get_notification_thresholds(self) -> list[int]:
        raw = self.get("notification_thresholds", "[50, 75, 90, 100]")
        try:
            parsed = json.loads(raw)
            return validate_thresholds(parsed)
        except Exception:
            return [50, 75, 90, 100]

    def set_notification_thresholds(self, thresholds: list[int | str]) -> list[int]:
        cleaned = validate_thresholds(thresholds)
        self.set("notification_thresholds", json.dumps(cleaned))
        return cleaned

    def get_week_start_day(self) -> int:
        try:
            day = int(self.get("week_start_day", "0"))
            return day if 0 <= day <= 6 else 0
        except ValueError:
            return 0
