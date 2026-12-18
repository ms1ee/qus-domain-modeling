"""Database mode selection (SQLite is the active backend)."""
from config.settings import FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_system_event


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend. Returns the active mode name or None."""
        if not prefer_sqlite:
            print("[DB] MySQL is not available in this environment; using SQLite instead.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; falling back to SQLite")
        if self.switch_to_sqlite():
            return self.current_mode
        return None

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and initialise the schema."""
        db_manager.db_path = FILE_PATHS["database_file"]
        if init_database(quiet=False):
            self.current_mode = self.MODE_SQLITE
            log_system_event("DB_MODE", f"Active mode: sqlite ({db_manager.db_path})")
            return True
        self.current_mode = None
        return False


db_mode_manager = DatabaseModeManager()
