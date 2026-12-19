"""Database mode selection. This build uses SQLite (Python sqlite3)."""
from config.settings import DB_PATH
from utils.database import db_manager
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"


class DatabaseModeManager:
    """Selects and switches the active database backend."""

    def __init__(self):
        self.current_mode = SQLITE_MODE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend. Only SQLite is available, so it is always chosen."""
        mode = SQLITE_MODE
        if not prefer_sqlite:
            log_system_event("database_mode", "MySQL backend is not available; using SQLite")
        self.current_mode = mode
        log_system_event("database_mode", f"Active database mode: {mode}")
        return mode

    def switch_to_sqlite(self):
        """Point the database manager at the default SQLite file."""
        db_manager.set_db_path(DB_PATH)
        self.current_mode = SQLITE_MODE
        log_system_event("database_mode", f"Switched to SQLite at {DB_PATH}")
        return True


db_mode_manager = DatabaseModeManager()
