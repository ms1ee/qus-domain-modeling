"""Database mode selection. SQLite is the default (no MySQL server is available)."""

from config.settings import FILE_PATHS
from utils.logger import log_system_event


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.mode = self.MODE_SQLITE
        self.db_file = FILE_PATHS["db_file"]

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode. Falls back to SQLite when MySQL is unavailable."""
        if prefer_sqlite:
            return self.switch_to_sqlite()
        log_system_event(
            "DB_MODE",
            "MySQL driver is not available in this build; falling back to SQLite",
        )
        return self.switch_to_sqlite()

    def switch_to_sqlite(self) -> str:
        """Switch the active mode to SQLite and return the mode name."""
        self.mode = self.MODE_SQLITE
        log_system_event("DB_MODE", f"Using SQLite database file {self.db_file}")
        return self.mode


db_mode_manager = DatabaseModeManager()
