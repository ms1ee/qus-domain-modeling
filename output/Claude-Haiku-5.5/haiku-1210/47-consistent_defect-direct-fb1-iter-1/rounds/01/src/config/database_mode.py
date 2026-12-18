"""Database mode selection. SQLite is the default and only available backend."""
import threading

from config.database import DATABASE_CONFIG
from utils.logger import log_system_event


class DatabaseModeManager:
    """Tracks which database backend is active."""

    def __init__(self):
        self._lock = threading.Lock()
        self._mode = DATABASE_CONFIG["mode"]

    @property
    def mode(self):
        return self._mode

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name ("sqlite")."""
        if prefer_sqlite:
            self.switch_to_sqlite()
            return "sqlite"
        log_system_event(
            "database_mode",
            "MySQL requested but no MySQL driver is available; using SQLite",
        )
        self.switch_to_sqlite()
        return "sqlite"

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite. Returns True."""
        with self._lock:
            self._mode = "sqlite"
        return True


db_mode_manager = DatabaseModeManager()
