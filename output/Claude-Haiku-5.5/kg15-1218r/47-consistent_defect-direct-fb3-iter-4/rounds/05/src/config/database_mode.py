"""Database mode selection. SQLite is the default (and currently only) mode."""
from config.settings import DATABASE_PATH, DB_MODE_SQLITE
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if prefer_sqlite:
            return self.switch_to_sqlite()
        log_error("database mode", "MySQL is not available in this environment; using SQLite")
        print("MySQL is not available in this environment. Using SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and mark SQLite as active."""
        from utils.database import db_manager  # lazy import avoids circular dependency

        db_manager.db_path = DATABASE_PATH
        self.mode = DB_MODE_SQLITE
        log_system_event("database mode", f"Using SQLite database at {DATABASE_PATH}")
        return self.mode


db_mode_manager = DatabaseModeManager()
