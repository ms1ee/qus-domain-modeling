"""Database mode selection. Only SQLite is available in this environment."""
from config.settings import FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database mode and return its name."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL requested but unavailable; using SQLite")
            print("MySQL is not available in this environment. Falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file and create the tables. Returns bool."""
        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        return init_database()


db_mode_manager = DatabaseModeManager()
