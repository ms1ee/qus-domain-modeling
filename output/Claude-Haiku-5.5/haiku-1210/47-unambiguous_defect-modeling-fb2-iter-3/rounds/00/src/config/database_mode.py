"""Database mode selection. SQLite is the default (and currently only) backend."""
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses which database backend the system uses."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        MySQL is not available in this build, so any request falls back to SQLite.
        """
        if prefer_sqlite:
            self.current_mode = self.SQLITE
        else:
            log_error(
                "database_mode",
                "MySQL backend is not available in this build; falling back to SQLite.",
            )
            self.current_mode = self.SQLITE
        log_system_event("DATABASE_MODE", f"mode={self.current_mode}")
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite. Returns True on success."""
        self.current_mode = self.SQLITE
        log_system_event("DATABASE_MODE", "switched to sqlite")
        return True


db_mode_manager = DatabaseModeManager()
