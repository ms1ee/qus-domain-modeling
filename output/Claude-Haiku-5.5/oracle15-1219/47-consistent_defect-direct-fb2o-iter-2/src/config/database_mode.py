"""Database mode selection. Only SQLite is available in this environment."""

from config.settings import DB_PATH
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database backend and return the active mode name."""
        if not prefer_sqlite:
            print("[INFO] MySQL is not available in this environment. Using SQLite instead.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and reset pooled connections."""
        db_manager.db_path = DB_PATH
        db_manager.reset_pool()
        self.mode = self.SQLITE
        log_system_event("database_mode", f"SQLite mode active, file={DB_PATH}")
        return True


db_mode_manager = DatabaseModeManager()
