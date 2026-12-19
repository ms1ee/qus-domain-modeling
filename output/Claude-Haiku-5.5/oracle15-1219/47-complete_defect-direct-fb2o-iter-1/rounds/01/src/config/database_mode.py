"""Database mode selection. SQLite is the default (and currently only) mode."""

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event, log_error


class DatabaseModeManager:
    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment; falling back to SQLite.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        try:
            db_manager.set_database_path(FILE_PATHS["database"])
            self.mode = "sqlite"
            log_system_event("DB_MODE", f"SQLite mode active: {FILE_PATHS['database']}")
            return True
        except Exception as exc:  # defensive: never crash on mode switch
            log_error("DB_MODE", str(exc))
            print("Could not switch to SQLite mode. See logs/system.log for details.")
            return False


db_mode_manager = DatabaseModeManager()
