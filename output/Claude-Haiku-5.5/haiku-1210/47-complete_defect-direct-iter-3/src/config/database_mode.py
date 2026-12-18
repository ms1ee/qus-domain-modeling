"""Database mode selection. Only SQLite is available in this environment."""
from config.settings import FILE_PATHS
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name ('sqlite')."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "Requested non-SQLite mode is unavailable; using SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the shared database manager at the SQLite file and activate SQLite mode."""
        from utils.database import db_manager

        db_manager.db_path = FILE_PATHS["database_file"]
        self.mode = "sqlite"
        log_system_event("DB_MODE", f"SQLite mode active: {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
