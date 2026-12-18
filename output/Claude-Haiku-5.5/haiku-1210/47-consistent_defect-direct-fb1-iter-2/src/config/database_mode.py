"""Database mode selection (SQLite is the default and only available mode here)."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            print("MySQL is not available in this environment; falling back to SQLite.")
            log_system_event("DB_MODE", "MySQL unavailable, using SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Activate SQLite mode. Returns True when the database can be opened."""
        db_manager.reconfigure(FILE_PATHS["database"])
        self.mode = self.SQLITE
        ok = db_manager.test_connection()
        if ok:
            log_system_event("DB_MODE", f"SQLite mode active: {db_manager.db_path}")
        else:
            print(f"Error: could not open the SQLite database at {db_manager.db_path}.")
        return ok


db_mode_manager = DatabaseModeManager()
