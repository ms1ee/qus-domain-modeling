"""Database mode selection. Only the standard library is available, so SQLite is the active mode."""
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"


class DatabaseModeManager:
    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL driver is unavailable (standard library only); using SQLite")
        self.current_mode = SQLITE_MODE
        log_system_event("DB_MODE", f"active mode: {self.current_mode}")
        return self.current_mode

    def switch_to_sqlite(self):
        from config.settings import FILE_PATHS
        from utils.database import db_manager

        db_manager.db_path = FILE_PATHS["database"]
        self.current_mode = SQLITE_MODE
        log_system_event("DB_MODE", "switched to SQLite")
        return True


db_mode_manager = DatabaseModeManager()
