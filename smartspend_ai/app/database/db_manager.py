"""Thread-safe SQLite database manager with transaction support."""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from app.database.migrations import run_migrations

logger = logging.getLogger(__name__)


def resolve_default_db_path(app_name: str = "smartspend_ai") -> Path:
    """Resolve an appropriate writable SQLite path for Android or desktop platforms."""
    try:
        from kivy.utils import platform

        if platform == "android":
            from android.storage import app_storage_path

            base = Path(app_storage_path())
            base.mkdir(parents=True, exist_ok=True)
            return base / "smartspend.db"
    except Exception:
        pass

    env_path = os.environ.get("SMARTSPEND_DB_PATH")
    if env_path:
        path = Path(env_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    base = Path.cwd() / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base / "smartspend.db"


class DatabaseManager:
    """Manages SQLite connections, migrations, and atomic transactions."""

    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        self.db_path = str(db_path) if db_path is not None else str(resolve_default_db_path())
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._persistent_conn: Optional[sqlite3.Connection] = None
        if self.db_path == ":memory:":
            self._persistent_conn = self._create_connection()
        self.initialize()

    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.db_path,
            detect_types=sqlite3.PARSE_DECLTYPES,
            check_same_thread=False,
            timeout=15.0,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        if self.db_path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def initialize(self) -> int:
        """Run pending migrations and return schema version."""
        with self.connection() as conn:
            return run_migrations(conn)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured SQLite connection."""
        with self._lock:
            if self._persistent_conn is not None:
                yield self._persistent_conn
                return
            conn = self._create_connection()
            try:
                yield conn
            finally:
                conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute operations inside an atomic BEGIN/COMMIT/ROLLBACK transaction."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN")
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def get_schema_version(self) -> int:
        with self.connection() as conn:
            row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
            return int(row[0]) if row else 0

    def close(self) -> None:
        with self._lock:
            if self._persistent_conn is not None:
                self._persistent_conn.close()
                self._persistent_conn = None
