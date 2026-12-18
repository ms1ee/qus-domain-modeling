"""Database mode selection (SQLite is the default)."""
from config.database import DATABASE_MODE, SQLITE_DB_PATH
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend used by the application."""

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the name of the active mode."""
        if not prefer_sqlite:
            print("MySQL is not available in this environment. Falling back to SQLite.")
            log_system_event("DATABASE_MODE", "MySQL requested but unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        db_manager.db_path = SQLITE_DB_PATH
        self.current_mode = DATABASE_MODE
        log_system_event("DATABASE_MODE", f"SQLite mode active, file={SQLITE_DB_PATH}")
        return True


db_mode_manager = DatabaseModeManager()
