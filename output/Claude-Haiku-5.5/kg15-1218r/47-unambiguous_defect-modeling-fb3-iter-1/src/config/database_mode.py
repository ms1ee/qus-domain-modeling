"""Database mode selection. SQLite is the only backend available in this build."""
from config.settings import SQLITE_DB_PATH
from utils.database import db_manager, init_database
from utils.logger import log_system_event

MODE_SQLITE = "sqlite"


class DatabaseModeManager:
    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name or None."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL is unavailable in this build; falling back to SQLite")
        return MODE_SQLITE if self.switch_to_sqlite() else None

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file. Returns True when connectable."""
        db_manager.set_db_path(SQLITE_DB_PATH)
        init_database()
        self.current_mode = MODE_SQLITE
        log_system_event("DB_MODE", f"using sqlite database at {SQLITE_DB_PATH}")
        return db_manager.test_connection()


db_mode_manager = DatabaseModeManager()
