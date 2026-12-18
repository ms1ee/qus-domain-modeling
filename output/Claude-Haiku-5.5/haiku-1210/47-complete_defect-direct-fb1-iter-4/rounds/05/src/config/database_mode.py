"""Database mode selection. The SQLite backend is the default and only available mode."""

from config.settings import DATABASE_SETTINGS
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and switches the database backend."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.mode = "sqlite"

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        MySQL is not available in this environment, so every request
        resolves to SQLite.
        """
        if prefer_sqlite:
            self.mode = "sqlite"
        else:
            print("MySQL server is not available in this environment. Using SQLite instead.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; falling back to SQLite")
            self.mode = "sqlite"
        log_system_event("DB_MODE", f"database mode selected: {self.mode}")
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active database to the configured SQLite file."""
        from utils.database import db_manager

        self.mode = "sqlite"
        db_manager.set_db_path(DATABASE_SETTINGS["sqlite_path"])
        log_system_event("DB_MODE", f"switched to sqlite: {db_manager.db_path}")
        return self.mode


db_mode_manager = DatabaseModeManager()
