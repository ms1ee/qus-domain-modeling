"""Database mode selection. SQLite is the default (and currently only available) mode."""
from config.settings import FILE_PATHS
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL drivers are not available, so SQLite is used."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL is not available in this build; using SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the shared database manager to the default SQLite database file."""
        from utils.database import db_manager

        db_manager.db_path = FILE_PATHS["database_file"]
        self.mode = self.SQLITE
        log_system_event("DB_MODE", f"SQLite mode active: {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
