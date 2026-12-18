"""Database mode selection.

SQLite is the only database mode available in this build because no MySQL
server is present. The manager keeps the mode so the system information
screen can report it.
"""
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if prefer_sqlite:
            self.current_mode = self.SQLITE
        else:
            log_error("DB_MODE", "MySQL is not available in this environment; falling back to SQLite.")
            self.current_mode = self.SQLITE
        log_system_event("DB_MODE", f"Selected database mode: {self.current_mode}")
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite."""
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", "Switched to SQLite mode")
        return True


db_mode_manager = DatabaseModeManager()
