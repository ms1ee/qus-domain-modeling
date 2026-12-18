"""Database mode selection (SQLite is the only available backend)."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Selects and switches the database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the connection layer to the SQLite database file."""
        db_manager.close_all()
        db_manager.db_path = FILE_PATHS["db_file"]
        self.mode = self.SQLITE
        log_system_event("DB_MODE", f"SQLite mode active: {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
