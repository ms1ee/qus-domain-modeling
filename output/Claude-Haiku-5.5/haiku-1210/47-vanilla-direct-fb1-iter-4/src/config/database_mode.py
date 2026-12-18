"""Database mode selection. SQLite is the default (and currently only) backend."""
import os

from config import settings
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend. Returns the active mode name."""
        if prefer_sqlite:
            self.switch_to_sqlite()
        else:
            print("MySQL is not available in this environment; falling back to SQLite.")
            log_system_event("database mode", "MySQL unavailable, falling back to SQLite")
            self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file. Returns True on success."""
        try:
            os.makedirs(os.path.dirname(settings.DB_FILE), exist_ok=True)
            db_manager.db_path = settings.DB_FILE
            self.mode = self.SQLITE
            log_system_event("database mode", f"SQLite selected: {settings.DB_FILE}")
            return True
        except OSError as exc:
            log_error("database mode", f"cannot prepare SQLite directory: {exc}")
            return False


db_mode_manager = DatabaseModeManager()
