"""Database mode selection. SQLite is the default (and currently only) backend."""

from utils.logger import log_system_event


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("MySQL support is not available in this build; falling back to SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self.mode = self.MODE_SQLITE
        log_system_event("database_mode", "active backend: sqlite")
        return True


db_mode_manager = DatabaseModeManager()
