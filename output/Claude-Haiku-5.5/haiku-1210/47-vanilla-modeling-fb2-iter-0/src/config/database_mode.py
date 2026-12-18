"""Database mode selection. SQLite is the supported backend in this build."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Tracks and switches the active database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self.supported_modes = (self.SQLITE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            log_system_event("database_mode",
                             "MySQL driver not available in this build; falling back to SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the default SQLite file. Returns True on success."""
        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        log_system_event("database_mode", f"SQLite active: {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
