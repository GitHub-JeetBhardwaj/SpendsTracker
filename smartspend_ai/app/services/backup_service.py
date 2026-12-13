"""Database backup and restore service (JSON snapshot + SQLite file backup)."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.database.db_manager import DatabaseManager
from app.utils.validators import ValidationError


class BackupService:
    """Exports and restores full application state safely."""

    BACKUP_FORMAT_VERSION = 1

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def export_json_backup(self, target_path: str | Path) -> Path:
        """Export all database tables to a portable UTF-8 JSON backup file."""
        target = Path(target_path)
        target.parent.mkdir(parents=True, exist_ok=True)

        with self.db.connection() as conn:
            categories = [dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY id").fetchall()]
            expenses = [dict(r) for r in conn.execute("SELECT * FROM expenses ORDER BY id").fetchall()]
            budgets = [dict(r) for r in conn.execute("SELECT * FROM budgets ORDER BY id").fetchall()]
            notifications = [
                dict(r) for r in conn.execute("SELECT * FROM notification_history ORDER BY id").fetchall()
            ]
            settings = [dict(r) for r in conn.execute("SELECT * FROM user_settings ORDER BY key").fetchall()]

        payload: dict[str, Any] = {
            "format_version": self.BACKUP_FORMAT_VERSION,
            "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "schema_version": self.db.get_schema_version(),
            "data": {
                "categories": categories,
                "expenses": expenses,
                "budgets": budgets,
                "notification_history": notifications,
                "user_settings": settings,
            },
        }
        target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return target

    def restore_json_backup(self, backup_path: str | Path) -> dict[str, int]:
        """Validate and atomically restore a JSON backup file into SQLite."""
        src = Path(backup_path)
        if not src.exists():
            raise ValidationError(f"Backup file not found: {src}")

        try:
            payload = json.loads(src.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValidationError("Invalid JSON backup file.") from exc

        if not isinstance(payload, dict) or "data" not in payload:
            raise ValidationError("Unrecognized backup structure.")

        data = payload["data"]
        required_keys = {"categories", "expenses", "budgets", "user_settings"}
        if not required_keys.issubset(set(data.keys())):
            raise ValidationError("Backup is missing required tables.")

        with self.db.transaction() as conn:
            conn.execute("DELETE FROM notification_history")
            conn.execute("DELETE FROM expenses")
            conn.execute("DELETE FROM budgets")
            conn.execute("DELETE FROM categories")
            conn.execute("DELETE FROM user_settings")

            for cat in data["categories"]:
                conn.execute(
                    """
                    INSERT INTO categories (id, name, icon, color_hex, is_default, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cat["id"],
                        cat["name"],
                        cat.get("icon", "tag"),
                        cat.get("color_hex", "#546E7A"),
                        int(bool(cat.get("is_default", 0))),
                        cat["created_at"],
                        cat["updated_at"],
                    ),
                )

            for exp in data["expenses"]:
                conn.execute(
                    """
                    INSERT INTO expenses (
                        id, transaction_uid, title, amount, category_id,
                        expense_date, expense_time, payment_method, description,
                        source, external_ref, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        exp["id"],
                        exp["transaction_uid"],
                        exp["title"],
                        float(exp["amount"]),
                        exp["category_id"],
                        exp["expense_date"],
                        exp["expense_time"],
                        exp.get("payment_method", "UPI"),
                        exp.get("description", ""),
                        exp.get("source", "manual"),
                        exp.get("external_ref"),
                        exp["created_at"],
                        exp["updated_at"],
                    ),
                )

            for bud in data["budgets"]:
                conn.execute(
                    """
                    INSERT INTO budgets (id, period_type, category_id, amount, is_active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        bud["id"],
                        bud["period_type"],
                        bud.get("category_id"),
                        float(bud["amount"]),
                        int(bool(bud.get("is_active", 1))),
                        bud["created_at"],
                        bud["updated_at"],
                    ),
                )

            for notif in data.get("notification_history", []):
                conn.execute(
                    """
                    INSERT INTO notification_history (
                        id, scope_type, category_id, period_key, threshold_pct,
                        spent_amount, budget_amount, title, message, delivered_via, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        notif["id"],
                        notif["scope_type"],
                        notif.get("category_id"),
                        notif["period_key"],
                        int(notif["threshold_pct"]),
                        float(notif["spent_amount"]),
                        float(notif["budget_amount"]),
                        notif["title"],
                        notif["message"],
                        notif.get("delivered_via", "restored"),
                        notif["created_at"],
                    ),
                )

            for st in data["user_settings"]:
                conn.execute(
                    "INSERT INTO user_settings (key, value, updated_at) VALUES (?, ?, ?)",
                    (st["key"], st["value"], st["updated_at"]),
                )

        return {
            "categories": len(data["categories"]),
            "expenses": len(data["expenses"]),
            "budgets": len(data["budgets"]),
            "settings": len(data["user_settings"]),
        }

    def copy_sqlite_file(self, target_path: str | Path) -> Path:
        """Create a direct file copy of the SQLite database (non-memory only)."""
        if self.db.db_path == ":memory:":
            raise ValidationError("Cannot file-copy an in-memory database.")
        target = Path(target_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.db.db_path, target)
        return target
