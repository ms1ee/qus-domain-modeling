"""Database backend selection."""
import os

from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Selects the database backend. Only SQLite is available in this build."""

    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.mode = None
        self.supported_modes = (self.MODE_SQLITE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database mode and return its name."""
        if not prefer_sqlite:
            from utils.logger import log_system_event
            log_system_event("DB_MODE", "MySQL backend is not available; falling back to SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Activate SQLite mode and make sure the data directory exists."""
        try:
            os.makedirs(FILE_PATHS["data_dir"], exist_ok=True)
        except OSError as exc:
            from utils.logger import log_error
            log_error("DB_MODE", f"cannot create data directory: {exc}")
        self.mode = self.MODE_SQLITE
        from utils.logger import log_system_event
        log_system_event("DB_MODE", "SQLite mode selected")
        return self.mode


db_mode_manager = DatabaseModeManager()
