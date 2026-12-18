"""Database mode selection for the Library Management System."""
from config.settings import DB_PATH
from utils.database import db_manager
from utils.logger import log_system_event

MODE_SQLITE = "sqlite"


class DatabaseModeManager:
    """Selects the database backend. Only SQLite is available with the standard library."""

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("MySQL driver is not available with the standard library; using SQLite instead.")
            log_system_event("database_mode", "MySQL requested but unavailable; falling back to SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and reset pooled connections."""
        db_manager.db_path = DB_PATH
        db_manager.reset_pool()
        self.current_mode = MODE_SQLITE
        log_system_event("database_mode", f"SQLite mode active: {DB_PATH}")
        return True


db_mode_manager = DatabaseModeManager()
