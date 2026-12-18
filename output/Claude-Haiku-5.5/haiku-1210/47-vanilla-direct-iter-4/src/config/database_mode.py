"""Database mode selection. Only SQLite is available in this environment."""
from config.settings import FILE_PATHS
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "Requested non-SQLite mode is unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Activate SQLite mode using the configured database file."""
        from utils.database import db_manager

        db_manager.set_db_path(FILE_PATHS["database"])
        self.current_mode = "sqlite"
        log_system_event("DB_MODE", f"SQLite mode active: {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
