"""Database mode selection (SQLite is the default and only active backend)."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Selects and switches the active database mode."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Pick the database mode. SQLite is always used in this build."""
        if not prefer_sqlite:
            log_system_event(
                "DB_MODE",
                "MySQL server is not available in this build; falling back to SQLite",
            )
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", f"Active database mode: {self.current_mode}")
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active connection to the default SQLite database file."""
        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", "Switched to SQLite database")
        return True


db_mode_manager = DatabaseModeManager()
