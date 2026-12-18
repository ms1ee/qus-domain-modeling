"""Database mode selection. SQLite is the only backend available in this environment."""
from config import settings
from utils.logger import log_error, log_system_event

SQLITE_MODE = "sqlite"
MYSQL_MODE = "mysql"


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available here, so SQLite is used as fallback."""
        if prefer_sqlite:
            mode = SQLITE_MODE
        else:
            print("MySQL is not available in this environment. Falling back to SQLite.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; using SQLite")
            mode = SQLITE_MODE
        self.current_mode = mode
        log_system_event("DB_MODE", f"Selected database mode: {mode}")
        return mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and verify the connection."""
        from utils.database import db_manager

        try:
            db_manager.db_path = settings.DB_PATH
            db_manager.reset_pool()
            self.current_mode = SQLITE_MODE
            connected = db_manager.test_connection()
            log_system_event("DB_MODE", f"Switched to SQLite at {settings.DB_PATH}; connected={connected}")
            return connected
        except Exception as exc:  # never let a switch failure crash the program
            log_error("switch_to_sqlite", repr(exc))
            return False


db_mode_manager = DatabaseModeManager()
