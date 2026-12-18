"""Database mode selection. Only SQLite is available in this environment."""
from config.settings import DB_MODE_SQLITE, DEFAULT_DB_PATH
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses and switches the database backend."""

    def __init__(self):
        self.mode = DB_MODE_SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available, so SQLite is always used."""
        if not prefer_sqlite:
            print("[INFO] MySQL server is not available in this environment; using SQLite.")
        self.mode = DB_MODE_SQLITE
        log_system_event("DB_MODE", f"Database mode selected: {self.mode}")
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the default SQLite file and initialise it."""
        try:
            db_manager.db_path = DEFAULT_DB_PATH
            db_manager.close_all()
            self.mode = DB_MODE_SQLITE
            log_system_event("DB_MODE", f"Switched to SQLite at {DEFAULT_DB_PATH}")
            return init_database(verbose=False)
        except Exception as exc:  # keep the program running even if switching fails
            log_error("SWITCH_TO_SQLITE", repr(exc))
            return False


db_mode_manager = DatabaseModeManager()
