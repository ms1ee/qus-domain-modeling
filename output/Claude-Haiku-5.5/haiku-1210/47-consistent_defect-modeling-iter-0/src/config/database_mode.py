"""Database mode selection. SQLite is the only backend available in this deployment."""
from __future__ import annotations

import threading

from utils.database import db_manager
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"


class DatabaseModeManager:
    """Chooses and switches the active database mode."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.mode: str | None = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode and return its name ('sqlite')."""
        with self._lock:
            if not prefer_sqlite:
                log_system_event("DB_MODE", "MySQL is not available in this deployment; using SQLite")
            self.mode = SQLITE_MODE
            log_system_event("DB_MODE", f"mode selected: {self.mode}")
            return self.mode

    def switch_to_sqlite(self) -> bool:
        """Switch to SQLite and reconnect. Returns True when the connection works."""
        with self._lock:
            self.mode = SQLITE_MODE
            ok = db_manager.reconnect()
            log_system_event("DB_MODE", "switched to SQLite" if ok else "switch to SQLite failed")
            return ok


db_mode_manager = DatabaseModeManager()
