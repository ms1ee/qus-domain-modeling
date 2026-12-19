"""Database mode selection. SQLite is the default (and currently only) backend."""
from utils.logger import log_system_event


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available in this build, so SQLite is used."""
        if not prefer_sqlite:
            log_system_event("database_mode", "MySQL is unavailable; falling back to SQLite")
        self.current_mode = self.MODE_SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite."""
        self.current_mode = self.MODE_SQLITE
        log_system_event("database_mode", "switched to SQLite")
        return True


db_mode_manager = DatabaseModeManager()
