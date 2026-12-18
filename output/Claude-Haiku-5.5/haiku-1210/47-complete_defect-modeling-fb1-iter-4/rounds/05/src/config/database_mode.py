"""Database mode selection. SQLite is the default (and currently only available) mode."""
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the chosen mode name."""
        if prefer_sqlite:
            chosen = self.SQLITE
        else:
            log_system_event("DATABASE_MODE",
                             "MySQL server not available in this environment; falling back to SQLite.")
            chosen = self.SQLITE
        self.mode = chosen
        log_system_event("DATABASE_MODE", f"Using database mode: {chosen}")
        return chosen

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite."""
        self.mode = self.SQLITE
        log_system_event("DATABASE_MODE", "Switched to SQLite mode.")
        return True

    def is_sqlite(self):
        return self.mode == self.SQLITE


db_mode_manager = DatabaseModeManager()
