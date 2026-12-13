"""SQLite schema migrations and default data seeding."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from typing import Callable

from app.utils.constants import DEFAULT_CATEGORIES, DEFAULT_SETTINGS

logger = logging.getLogger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _migration_001_initial_schema(conn: sqlite3.Connection) -> None:
    """Create core tables, foreign keys, indexes, and seed default categories/settings."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE COLLATE NOCASE,
            icon TEXT NOT NULL DEFAULT 'tag',
            color_hex TEXT NOT NULL DEFAULT '#546E7A',
            is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transaction_uid TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            amount REAL NOT NULL CHECK (amount > 0),
            category_id INTEGER NOT NULL,
            expense_date TEXT NOT NULL,
            expense_time TEXT NOT NULL,
            payment_method TEXT NOT NULL DEFAULT 'UPI',
            description TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT 'manual',
            external_ref TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE RESTRICT
        );

        CREATE INDEX IF NOT EXISTS idx_expenses_date_time
            ON expenses (expense_date DESC, expense_time DESC);
        CREATE INDEX IF NOT EXISTS idx_expenses_category
            ON expenses (category_id);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_expenses_source_ext_ref
            ON expenses (source, external_ref)
            WHERE external_ref IS NOT NULL;

        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            period_type TEXT NOT NULL CHECK (
                period_type IN ('daily', 'weekly', 'monthly', 'category_monthly')
            ),
            category_id INTEGER,
            amount REAL NOT NULL CHECK (amount >= 0),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
        );

        CREATE UNIQUE INDEX IF NOT EXISTS idx_budgets_scope
            ON budgets (period_type, IFNULL(category_id, -1));

        CREATE TABLE IF NOT EXISTS notification_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope_type TEXT NOT NULL CHECK (
                scope_type IN ('daily', 'weekly', 'monthly', 'category')
            ),
            category_id INTEGER,
            period_key TEXT NOT NULL,
            threshold_pct INTEGER NOT NULL,
            spent_amount REAL NOT NULL,
            budget_amount REAL NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            delivered_via TEXT NOT NULL DEFAULT 'in_app',
            created_at TEXT NOT NULL,
            FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
        );

        CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedup
            ON notification_history (
                scope_type,
                IFNULL(category_id, -1),
                period_key,
                threshold_pct
            );

        CREATE TABLE IF NOT EXISTS user_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )

    now = _utc_now_iso()
    for name, icon, color_hex in DEFAULT_CATEGORIES:
        conn.execute(
            """
            INSERT OR IGNORE INTO categories (name, icon, color_hex, is_default, created_at, updated_at)
            VALUES (?, ?, ?, 1, ?, ?)
            """,
            (name, icon, color_hex, now, now),
        )

    for key, value in DEFAULT_SETTINGS.items():
        conn.execute(
            """
            INSERT OR IGNORE INTO user_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            """,
            (key, value, now),
        )


MIGRATIONS: list[tuple[int, str, Callable[[sqlite3.Connection], None]]] = [
    (1, "initial_schema_and_seed", _migration_001_initial_schema),
]


def run_migrations(conn: sqlite3.Connection) -> int:
    """Apply all pending schema migrations transactionally and return current version."""
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """
    )
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
    current_version = int(row[0]) if row else 0

    for version, name, fn in MIGRATIONS:
        if version > current_version:
            logger.info("Applying database migration v%d: %s", version, name)
            with conn:
                fn(conn)
                conn.execute(
                    "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                    (version, name, _utc_now_iso()),
                )
            current_version = version

    return current_version
