"""Database mode selection (SQLite is the supported mode in this build)."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"
MYSQL_MODE = "mysql"


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        No MySQL server or driver is bundled, so the program always falls
        back to SQLite and reports the fallback in the system log.
        """
        if not prefer_sqlite:
            log_system_event(
                "database_mode",
                "MySQL is not available in this build; falling back to SQLite",
            )
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Activate the SQLite database file configured in FILE_PATHS."""
        db_manager.db_path = FILE_PATHS["database"]
        self.mode = SQLITE_MODE
        log_system_event("database_mode", f"Using SQLite database at {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
