"""Database mode selection (SQLite is the default and only available mode)."""
from config.settings import DEFAULT_DB_PATH
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment. Falling back to SQLite.")
            log_error("select_database_mode", "MySQL requested but unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the database layer to the SQLite database file."""
        from utils.database import db_manager

        db_manager.db_path = DEFAULT_DB_PATH
        self.mode = self.MODE_SQLITE
        log_system_event("database_mode", f"SQLite mode active: {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
