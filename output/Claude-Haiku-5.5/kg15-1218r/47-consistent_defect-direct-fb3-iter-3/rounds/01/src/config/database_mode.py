"""Database mode selection. SQLite is the active backend in this build."""
from config.settings import DB_FILE
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and switches the database backend."""

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name ("sqlite")."""
        if prefer_sqlite:
            self.switch_to_sqlite()
        else:
            # MySQL is not available in this build; fall back to SQLite.
            log_system_event("DB_MODE", "MySQL backend unavailable; falling back to SQLite")
            self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file."""
        db_manager.db_path = DB_FILE
        db_manager.reset_pool()
        self.mode = "sqlite"
        log_system_event("DB_MODE", f"SQLite mode active: {DB_FILE}")
        return True


db_mode_manager = DatabaseModeManager()
