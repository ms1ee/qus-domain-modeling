"""Database mode selection. In this environment only the SQLite backend is available."""
import sqlite3

from config.settings import FILE_PATHS
from utils.database import db_manager, ensure_schema
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name ("sqlite") or None on failure."""
        if not prefer_sqlite:
            print("Note: MySQL is not available in this environment; using SQLite instead.")
        return self.SQLITE if self.switch_to_sqlite() else None

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and make sure the schema exists."""
        try:
            db_manager.close_all()
            db_manager.db_path = FILE_PATHS["db_file"]
            schema_ok = ensure_schema()
            connected = db_manager.test_connection()
            if schema_ok and connected:
                self.current_mode = self.SQLITE
                log_system_event("database_mode", f"SQLite mode active: {db_manager.db_path}")
                return True
            log_error("database_mode", "SQLite mode could not be fully initialised")
            return False
        except (OSError, sqlite3.Error) as exc:
            log_error("database_mode", str(exc))
            return False


db_mode_manager = DatabaseModeManager()
