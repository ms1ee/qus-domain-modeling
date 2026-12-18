"""Database mode selection. Only SQLite is available in this build."""
from utils.database import db_manager
from utils.logger import log_system_event
from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Selects and switches the active database backend."""

    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name in use."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL is not available in this build; falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file. Returns True on success."""
        db_manager.set_db_path(FILE_PATHS["db_file"])
        self.current_mode = self.MODE_SQLITE
        log_system_event("DB_MODE", f"Using SQLite database at {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
