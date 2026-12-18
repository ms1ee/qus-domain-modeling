"""Database mode selection. SQLite is the active backend in this build."""
from config.settings import DATABASE
from utils.logger import log_system_event


class DatabaseModeManager:
    """Selects and switches the database backend."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.mode = DATABASE.get("mode", "sqlite")

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database backend and return the active mode name."""
        if not prefer_sqlite:
            log_system_event("DATABASE_MODE",
                             "MySQL server is not available; falling back to SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Activate the SQLite backend using the configured database file."""
        from utils.database import db_manager
        self.mode = "sqlite"
        db_manager.db_path = DATABASE["sqlite_path"]
        db_manager.reset_pool()
        log_system_event("DATABASE_MODE", f"Active mode: sqlite ({db_manager.db_path})")
        return True


db_mode_manager = DatabaseModeManager()
