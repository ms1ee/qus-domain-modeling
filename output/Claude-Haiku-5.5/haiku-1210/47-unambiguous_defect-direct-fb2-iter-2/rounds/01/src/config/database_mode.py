"""Database mode selection. SQLite is the supported default mode."""
from config.settings import DATABASE, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses the database backend and points the database manager at it."""

    def __init__(self):
        self.mode = DATABASE["mode"]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL driver is not available; falling back to SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch to the SQLite database file configured in settings."""
        self.mode = "sqlite"
        db_manager.close_all()
        db_manager.db_path = FILE_PATHS["db_file"]
        log_system_event("DB_MODE", f"SQLite database: {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
