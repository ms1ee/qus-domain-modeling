"""Database mode selection. SQLite is the default and only available mode."""
from config.settings import DB_MODE_SQLITE, SQLITE_DB_PATH
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Selects and switches the active database mode."""

    def __init__(self):
        self.mode = DB_MODE_SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            log_error("select_database_mode", "MySQL driver not available; falling back to SQLite")
            print("[INFO] MySQL is not available in this environment. Using SQLite instead.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the database layer to the SQLite file configured in settings."""
        try:
            db_manager.db_path = SQLITE_DB_PATH
            self.mode = DB_MODE_SQLITE
            log_system_event("database_mode", f"Using SQLite database at {SQLITE_DB_PATH}")
            return True
        except Exception as exc:  # keep the program running
            log_error("switch_to_sqlite", repr(exc))
            return False


db_mode_manager = DatabaseModeManager()
