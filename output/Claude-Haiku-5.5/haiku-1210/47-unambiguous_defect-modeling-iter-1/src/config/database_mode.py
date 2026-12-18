"""Database mode selection. SQLite is the default mode in this deployment."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name."""
        if not prefer_sqlite:
            print("Note: MySQL server is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the database layer to SQLite using the configured database file."""
        db_manager.db_path = FILE_PATHS["db_path"]
        self.current_mode = self.MODE_SQLITE
        log_system_event("DB_MODE", f"SQLite mode selected: {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
