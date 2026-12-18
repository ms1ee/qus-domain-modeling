"""Database mode selection. SQLite is the only backend available without external drivers."""
from config import settings
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    def __init__(self):
        self.mode = "sqlite"

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return the active mode name."""
        if not prefer_sqlite:
            print("MySQL support is not available in this environment; using SQLite instead.")
            log_system_event("database_mode", "MySQL requested but unavailable; falling back to SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Activate SQLite mode and make sure the schema exists. Returns True on success."""
        from utils.database import db_manager, init_database

        self.mode = "sqlite"
        db_manager.set_db_path(settings.FILE_PATHS["db_file"])
        ok = init_database()
        log_system_event("database_mode", f"SQLite mode active: {db_manager.db_path}")
        return ok


db_mode_manager = DatabaseModeManager()
