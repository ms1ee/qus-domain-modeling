"""Database mode selection for the library system."""

from config import settings


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        No MySQL server is available in this build, so SQLite is always used.
        """
        if not prefer_sqlite:
            from utils.logger import log_system_event
            log_system_event("database_mode", "MySQL is not available; using SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        from utils.database import db_manager
        db_manager.db_path = settings.DB_PATH
        self.current_mode = "sqlite"
        return True


db_mode_manager = DatabaseModeManager()
