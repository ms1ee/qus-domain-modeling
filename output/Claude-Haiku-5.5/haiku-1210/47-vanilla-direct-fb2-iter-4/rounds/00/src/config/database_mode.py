"""Database mode selection. SQLite is the default and only available backend."""
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is unavailable here, so SQLite is used as fallback."""
        if prefer_sqlite:
            self.current_mode = self.SQLITE
        else:
            log_system_event(
                "DB_MODE",
                "MySQL was requested but no MySQL server is available; falling back to SQLite",
            )
            self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite."""
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", "Switched database mode to SQLite")
        return True


db_mode_manager = DatabaseModeManager()
