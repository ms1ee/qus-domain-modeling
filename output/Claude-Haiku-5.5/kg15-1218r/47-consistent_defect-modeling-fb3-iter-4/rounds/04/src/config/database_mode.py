"""Database mode selection. SQLite is the default (and currently only) backend."""
from config import settings as _settings
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self) -> None:
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            # MySQL is not available in this environment, so fall back to SQLite.
            log_system_event("database_mode", "MySQL requested but unavailable; falling back to SQLite")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self) -> str:
        """Point the database manager at the SQLite database file (read at call time)."""
        db_manager.db_path = _settings.FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        log_system_event("database_mode", f"Using SQLite database at {db_manager.db_path}")
        return self.SQLITE


db_mode_manager = DatabaseModeManager()
