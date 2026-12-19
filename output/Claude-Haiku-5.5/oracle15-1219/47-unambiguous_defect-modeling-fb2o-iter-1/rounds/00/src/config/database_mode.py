"""Database mode selection. SQLite is the supported backend in this build."""
from config.settings import DATABASE_CONFIG
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("MySQL server is not available in this build. Falling back to SQLite.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        db_manager.reconfigure(DATABASE_CONFIG["db_file"])
        self.current_mode = "sqlite"
        log_system_event("DB_MODE", f"sqlite file={DATABASE_CONFIG['db_file']}")
        return True


db_mode_manager = DatabaseModeManager()
