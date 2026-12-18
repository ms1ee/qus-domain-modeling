"""Database mode selection. Only SQLite is available without a MySQL server."""

from utils.logger import log_system_event

SQLITE = "sqlite"
MYSQL = "mysql"


class DatabaseModeManager:
    """Tracks which database backend the program uses."""

    def __init__(self):
        self.mode = SQLITE
        self.available_modes = [SQLITE]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name in use."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL driver/server unavailable; falling back to SQLite")
        self.mode = SQLITE
        log_system_event("DB_MODE", f"Database mode selected: {self.mode}")
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite. Returns True on success."""
        self.mode = SQLITE
        log_system_event("DB_MODE", "Switched to SQLite")
        return True


db_mode_manager = DatabaseModeManager()
