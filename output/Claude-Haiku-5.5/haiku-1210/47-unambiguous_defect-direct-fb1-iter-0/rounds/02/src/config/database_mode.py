"""Database mode selection (SQLite by default)."""

from config.database import SQLITE_DB_PATH
from utils.logger import log_system_event


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if prefer_sqlite:
            return self.switch_to_sqlite()
        print("MySQL driver is not available in this environment; falling back to SQLite.")
        log_system_event("DATABASE_MODE", "MySQL requested but unavailable; using SQLite")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        from utils.database import db_manager

        db_manager.db_path = SQLITE_DB_PATH
        self.current_mode = self.MODE_SQLITE
        log_system_event("DATABASE_MODE", f"SQLite mode active: {SQLITE_DB_PATH}")
        return self.MODE_SQLITE


db_mode_manager = DatabaseModeManager()
