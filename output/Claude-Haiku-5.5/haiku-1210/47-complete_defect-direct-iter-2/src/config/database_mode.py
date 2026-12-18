"""Database mode selection. Only SQLite is available in this environment."""
from utils.logger import log_system_event


class DatabaseModeManager:
    """Tracks which database backend is in use."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self.supported_modes = [self.SQLITE]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available, so SQLite is always chosen."""
        mode = self.SQLITE
        self.current_mode = mode
        log_system_event("database mode", f"selected={mode} prefer_sqlite={prefer_sqlite}")
        return mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite."""
        self.current_mode = self.SQLITE
        log_system_event("database mode", "switched to sqlite")
        return True


db_mode_manager = DatabaseModeManager()
