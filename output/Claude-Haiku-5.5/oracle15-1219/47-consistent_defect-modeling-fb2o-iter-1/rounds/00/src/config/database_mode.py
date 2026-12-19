"""Database mode selection. SQLite is the supported backend in this environment."""
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"
MYSQL_MODE = "mysql"


class DatabaseModeManager:
    """Selects and tracks the active database backend."""

    def __init__(self):
        self.mode = None
        self.supported_modes = [SQLITE_MODE]

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database backend and return the selected mode name."""
        if prefer_sqlite:
            return self.switch_to_sqlite()
        print("MySQL support is not available in this environment. Falling back to SQLite.")
        log_system_event("DB_MODE", "MySQL requested but unavailable; using SQLite")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite and return the mode name."""
        self.mode = SQLITE_MODE
        log_system_event("DB_MODE", "Active database mode: sqlite")
        return SQLITE_MODE


db_mode_manager = DatabaseModeManager()
