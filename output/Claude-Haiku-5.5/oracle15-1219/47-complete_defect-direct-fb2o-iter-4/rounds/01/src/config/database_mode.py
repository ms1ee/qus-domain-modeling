"""Database mode selection. SQLite is the default backend because no MySQL server is available."""
import threading

from config.settings import FILE_PATHS
from utils.logger import log_system_event


class DatabaseModeManager:
    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.mode = "sqlite"
        self._lock = threading.Lock()

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend. Returns the active mode name."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment; falling back to SQLite.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite (the default database file)."""
        from utils.database import db_manager

        with self._lock:
            self.mode = "sqlite"
            db_manager.switch_db_path(FILE_PATHS["sqlite_db"])
            log_system_event("DB_MODE", f"using SQLite database {FILE_PATHS['sqlite_db']}")
        return True


db_mode_manager = DatabaseModeManager()
