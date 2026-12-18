"""Database mode selection. SQLite is the active mode in this deployment."""
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = self.SQLITE
        self.available_modes = [self.SQLITE]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. No MySQL server is available, so SQLite is always used."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL is not available; falling back to SQLite")
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite."""
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", "Switched to SQLite database mode")
        return True


db_mode_manager = DatabaseModeManager()
