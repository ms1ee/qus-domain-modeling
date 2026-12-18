"""Database mode selection. SQLite is the only backend available in this build."""

from config.database import SQLITE_DB_PATH
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self) -> None:
        self.current_mode: str | None = None

    def switch_to_sqlite(self) -> bool:
        """Point the database manager at the SQLite file and verify connectivity."""
        db_manager.db_path = SQLITE_DB_PATH
        if not db_manager.test_connection():
            log_error("switch_to_sqlite", f"cannot connect to {SQLITE_DB_PATH}")
            self.current_mode = None
            return False
        self.current_mode = self.MODE_SQLITE
        log_system_event("DB_MODE", f"sqlite:{SQLITE_DB_PATH}")
        return True

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode and return its name ('sqlite' or 'unavailable')."""
        if not prefer_sqlite:
            print("  MySQL is not available in this environment; using SQLite instead.")
            log_error("select_database_mode", "MySQL requested but unavailable; falling back to SQLite")
        if self.switch_to_sqlite():
            return self.MODE_SQLITE
        return "unavailable"


db_mode_manager = DatabaseModeManager()
