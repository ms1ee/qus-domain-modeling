"""Database mode selection. SQLite is the default (and currently only) backend."""
from config.settings import DATABASE_FILE
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Selects and activates the database mode used by the application."""

    MODE_SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database mode and return the active mode name (None if unavailable)."""
        if not prefer_sqlite:
            log_system_event("db_mode", "Non-SQLite backends are not available; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and verify the connection."""
        db_manager.db_path = DATABASE_FILE
        if db_manager.test_connection():
            self.current_mode = self.MODE_SQLITE
            log_system_event("db_mode", f"SQLite mode active: {DATABASE_FILE}")
            return True
        self.current_mode = None
        log_error("db_mode", f"SQLite connection failed: {DATABASE_FILE}")
        return False


db_mode_manager = DatabaseModeManager()
