"""Database mode selection. SQLite is the only mode available in this build."""
from config import settings
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and applies the database backend."""

    def __init__(self):
        self.mode = "sqlite"

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            message = "MySQL is not available in this environment; falling back to SQLite."
            log_system_event("database_mode", message)
            print(message)
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        db_manager.db_path = settings.SQLITE_DB_PATH
        self.mode = "sqlite"
        log_system_event("database_mode", f"sqlite:{settings.SQLITE_DB_PATH}")
        return True


db_mode_manager = DatabaseModeManager()
