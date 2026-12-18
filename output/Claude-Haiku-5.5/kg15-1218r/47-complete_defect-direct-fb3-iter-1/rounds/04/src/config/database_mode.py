"""Database mode selection. Only the SQLite backend is available in this build."""
import threading

from utils.database import db_manager
from utils.logger import log_system_event
from config.settings import DATABASE_PATH


class DatabaseModeManager:
    """Selects and tracks the active database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None
        self._lock = threading.Lock()

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database backend and return its name."""
        if not prefer_sqlite:
            log_system_event("database mode",
                             "MySQL is not available in this build; using SQLite instead.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Activate SQLite mode and return the mode name."""
        with self._lock:
            if not db_manager.db_path:
                db_manager.db_path = DATABASE_PATH
            self.mode = self.SQLITE
        log_system_event("database mode", f"SQLite selected: {db_manager.db_path}")
        return self.mode


db_mode_manager = DatabaseModeManager()
