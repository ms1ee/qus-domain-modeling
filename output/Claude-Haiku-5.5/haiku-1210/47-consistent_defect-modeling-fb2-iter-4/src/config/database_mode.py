"""Database mode selection. SQLite is the default and currently the only backend."""
from utils.logger import log_system_event


class DatabaseModeManager:
    """Keeps track of the active database backend."""

    def __init__(self):
        self.mode = "sqlite"

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode and return its name."""
        if prefer_sqlite:
            self.switch_to_sqlite()
        else:
            print("MySQL support is not available in this build. Falling back to SQLite.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; using SQLite")
            self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active backend to SQLite."""
        self.mode = "sqlite"
        log_system_event("DB_MODE", "using SQLite database")
        return True


db_mode_manager = DatabaseModeManager()
