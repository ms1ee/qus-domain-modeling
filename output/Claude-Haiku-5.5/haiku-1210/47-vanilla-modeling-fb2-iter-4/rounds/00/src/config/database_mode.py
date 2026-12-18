"""Database mode selection (SQLite is the default and only built-in mode)."""
from config.database import DATABASE_CONFIG
from utils.logger import log_error, log_system_event

SQLITE_MODE = "sqlite"
MYSQL_MODE = "mysql"


class DatabaseModeManager:
    """Keeps track of the database mode in use."""

    def __init__(self):
        self.current_mode = SQLITE_MODE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the selected mode name."""
        if prefer_sqlite:
            return self.switch_to_sqlite()
        # No MySQL driver is available in this standard-library build; fall back safely.
        log_error("database_mode", "MySQL is not available; falling back to SQLite")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Switch to SQLite mode and return the mode name."""
        self.current_mode = SQLITE_MODE
        log_system_event("DB_MODE", "Using SQLite database mode")
        return self.current_mode

    def get_mode_config(self):
        """Return the configuration dictionary of the current mode."""
        return DATABASE_CONFIG.get(self.current_mode, {})


db_mode_manager = DatabaseModeManager()
