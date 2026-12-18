"""Database mode selection and switching."""
from config import database as database_config
from utils.database import db_manager
from utils.logger import log_system_event, log_error


class DatabaseModeManager:
    """Selects and tracks the active database backend."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name or None on failure."""
        if not prefer_sqlite:
            print("MySQL driver is not available in this environment; falling back to SQLite.")
        if self.switch_to_sqlite():
            return self.mode
        return None

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file. Returns True on success."""
        try:
            db_manager.db_path = database_config.SQLITE_PATH
            db_manager.create_tables()
            self.mode = "sqlite"
            log_system_event("database_mode", f"SQLite mode active: {database_config.SQLITE_PATH}")
            return True
        except Exception as exc:  # keep the program running
            log_error("database_mode", f"Failed to switch to SQLite: {exc}")
            print(f"Error: could not activate SQLite database: {exc}")
            self.mode = None
            return False


db_mode_manager = DatabaseModeManager()
