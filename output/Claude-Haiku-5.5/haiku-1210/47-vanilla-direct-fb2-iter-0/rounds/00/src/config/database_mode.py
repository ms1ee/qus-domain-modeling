"""Database mode selection.

Only the SQLite mode is available in this environment (standard library sqlite3).
"""
from config.settings import DATABASE_PATH
from utils.logger import log_error, log_system_event

SQLITE_MODE = "sqlite"


class DatabaseModeManager:
    def __init__(self):
        self.mode = SQLITE_MODE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the selected mode name."""
        if not prefer_sqlite:
            log_system_event("database mode",
                             "MySQL is not available in this environment; using SQLite.")
        self.mode = SQLITE_MODE
        return self.mode

    def switch_to_sqlite(self):
        """Switch to SQLite mode and point the database manager at the default file."""
        try:
            from utils.database import db_manager
            db_manager.db_path = DATABASE_PATH
            self.mode = SQLITE_MODE
            return True
        except Exception as exc:  # defensive: never crash on mode switch
            log_error("switch to sqlite", repr(exc))
            return False


db_mode_manager = DatabaseModeManager()
