"""Database mode selection."""

from config.database import DATABASE_CONFIG
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name, or None on failure."""
        if not prefer_sqlite:
            print("MySQL driver is not available in this environment; falling back to SQLite.")
            log_system_event("database_mode", "MySQL unavailable, falling back to SQLite")
        if self.switch_to_sqlite():
            return self.MODE_SQLITE
        return None

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and create the schema."""
        db_manager.db_path = DATABASE_CONFIG["sqlite_path"]
        db_manager.reset_pool()
        ok = db_manager.initialize_schema()
        if ok:
            self.current_mode = self.MODE_SQLITE
            log_system_event("database_mode", f"SQLite active at {db_manager.db_path}")
        else:
            self.current_mode = None
        return ok


db_mode_manager = DatabaseModeManager()
