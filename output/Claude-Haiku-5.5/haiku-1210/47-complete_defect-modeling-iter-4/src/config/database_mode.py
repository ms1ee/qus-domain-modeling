"""Database mode selection. SQLite is the active (default) backend."""
from config import settings
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and switches the database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            message = "MySQL server is not available in this environment; falling back to SQLite."
            print(message)
            log_system_event("database_mode", message)
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        from utils.database import db_manager

        db_manager.db_path = settings.DB_PATH
        db_manager.close_all()
        self.mode = self.SQLITE
        log_system_event("database_mode", f"SQLite mode active: {settings.DB_PATH}")
        return True


db_mode_manager = DatabaseModeManager()
