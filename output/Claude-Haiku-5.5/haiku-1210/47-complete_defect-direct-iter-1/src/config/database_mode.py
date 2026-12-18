"""Database mode selection. Only SQLite is available in this build."""
from utils.logger import log_system_event

SQLITE = "sqlite"
MYSQL = "mysql"


class DatabaseModeManager:
    """Keeps track of which database backend is active."""

    def __init__(self):
        self.mode = None
        self.available_modes = [SQLITE]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. SQLite is the default and only available backend."""
        if prefer_sqlite:
            self.mode = SQLITE
        else:
            log_system_event(
                "DB_MODE",
                "MySQL is not available in this build; falling back to SQLite",
            )
            self.mode = SQLITE
        log_system_event("DB_MODE", f"active mode: {self.mode}")
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self.mode = SQLITE
        log_system_event("DB_MODE", "switched to SQLite")
        return True


db_mode_manager = DatabaseModeManager()
