"""Database mode selection. SQLite is the default (and currently only) mode."""

from config.settings import FILE_PATHS
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name ('sqlite' or 'mysql')."""
        if prefer_sqlite:
            self.current_mode = self.SQLITE
            return self.current_mode
        # No MySQL server is available in this deployment; fall back to SQLite.
        log_system_event("database_mode",
                         "MySQL was requested but is not available; falling back to SQLite")
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the default SQLite file. Returns connection status."""
        from utils.database import db_manager  # imported lazily to avoid circular imports

        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        log_system_event("database_mode", f"switched to SQLite: {db_manager.db_path}")
        return db_manager.test_connection()


db_mode_manager = DatabaseModeManager()
