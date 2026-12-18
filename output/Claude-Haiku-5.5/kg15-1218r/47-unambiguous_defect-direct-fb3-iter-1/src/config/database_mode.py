"""Database mode selection (SQLite by default)."""

from config.database import SQLITE_CONFIG
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Selects and switches the active database backend."""

    SUPPORTED_MODES = ("sqlite", "mysql")

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database mode and return its name.

        The standard library only provides SQLite, so MySQL requests fall back
        to SQLite with a notice.
        """
        if prefer_sqlite:
            return self.switch_to_sqlite()
        print("MySQL support is not available in this build. Falling back to SQLite.")
        log_system_event("db_mode", "MySQL unavailable, falling back to SQLite")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Point the database manager at the configured SQLite file."""
        db_manager.db_path = SQLITE_CONFIG["database"]
        self.current_mode = "sqlite"
        log_system_event("db_mode", f"SQLite mode active: {db_manager.db_path}")
        return self.current_mode


db_mode_manager = DatabaseModeManager()
