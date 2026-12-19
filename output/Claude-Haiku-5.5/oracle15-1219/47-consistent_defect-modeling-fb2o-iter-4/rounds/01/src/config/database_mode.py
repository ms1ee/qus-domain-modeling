"""Database mode selection. SQLite is the default and only available backend."""
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"
MYSQL_MODE = "mysql"


class DatabaseModeManager:
    """Tracks which database backend the system is using."""

    def __init__(self):
        self.mode = SQLITE_MODE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if prefer_sqlite:
            self.mode = SQLITE_MODE
        else:
            print("MySQL server is not available in this environment. Falling back to SQLite.")
            self.mode = SQLITE_MODE
        log_system_event("DB_MODE", f"active mode={self.mode}")
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self.mode = SQLITE_MODE
        log_system_event("DB_MODE", "switched to sqlite")
        return True


db_mode_manager = DatabaseModeManager()
