"""Database mode selection. SQLite is the active backend."""
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Tracks which database backend is in use."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available, so SQLite is used."""
        if prefer_sqlite:
            self.current_mode = self.SQLITE
        else:
            log_error("DB_MODE", "MySQL driver is not available; falling back to SQLite.")
            self.current_mode = self.SQLITE
        log_system_event("DB_MODE", f"mode={self.current_mode}")
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", "switched to sqlite")
        return True

    def get_mode(self):
        return self.current_mode


db_mode_manager = DatabaseModeManager()
