"""Database mode selection. SQLite is the default and only available backend."""
from config.settings import FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name, or None on failure."""
        if not prefer_sqlite:
            log_system_event(
                "database_mode",
                "MySQL is not available in this environment; falling back to SQLite",
            )
        if self.switch_to_sqlite():
            return self.mode
        return None

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and create the schema."""
        db_manager.set_db_path(FILE_PATHS["db_file"])
        ok = init_database()
        if ok:
            self.mode = "sqlite"
            log_system_event("database_mode", f"Using SQLite database at {db_manager.db_path}")
            return True
        self.mode = None
        return False


db_mode_manager = DatabaseModeManager()
