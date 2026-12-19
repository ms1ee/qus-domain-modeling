"""Database mode selection. SQLite is the default (and only available) mode."""
from utils.logger import log_system_event


class DatabaseModeManager:
    """Tracks which database backend is in use."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database mode. MySQL drivers are not in the standard library,
        so the system falls back to SQLite when MySQL is requested."""
        if prefer_sqlite:
            self.current_mode = self.SQLITE
        else:
            message = "MySQL is not available in this environment; using SQLite."
            print(message)
            log_system_event("database_mode", message)
            self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite."""
        self.current_mode = self.SQLITE
        log_system_event("database_mode", "switched to SQLite")
        return True


db_mode_manager = DatabaseModeManager()
