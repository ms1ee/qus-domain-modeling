"""Database mode selection. SQLite is the default and currently only supported mode."""

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Selects and switches the database backend."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None
        self.supported_modes = [self.SQLITE]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return the active mode name."""
        if not prefer_sqlite:
            message = "MySQL is not available in this environment; falling back to SQLite."
            log_system_event("DB_MODE", message)
            print(message)
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file. Returns True on success."""
        db_manager.close_all()
        db_manager.db_path = FILE_PATHS["db_file"]
        connected = db_manager.test_connection()
        if connected:
            self.current_mode = self.SQLITE
            log_system_event("DB_MODE", f"SQLite mode active: {db_manager.db_path}")
        else:
            log_error("DB_MODE", f"Could not open SQLite database {db_manager.db_path}")
        return connected


db_mode_manager = DatabaseModeManager()
