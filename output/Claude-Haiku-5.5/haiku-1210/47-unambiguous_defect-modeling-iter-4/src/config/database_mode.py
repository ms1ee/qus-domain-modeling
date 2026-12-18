"""Database mode selection. This build uses SQLite (no MySQL server available)."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. MySQL is unavailable, so SQLite is always used."""
        if not prefer_sqlite:
            log_system_event("db_mode", "MySQL requested but not available; using SQLite")
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Point the database manager at the default SQLite file and verify it."""
        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        return db_manager.test_connection()


db_mode_manager = DatabaseModeManager()
