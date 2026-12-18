"""Database mode selection. SQLite is the only mode available in this build."""
from config.settings import DATABASE_MODE, DATABASE_PATH
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    def __init__(self):
        self.mode = DATABASE_MODE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name ('sqlite')."""
        if not prefer_sqlite:
            log_system_event("db_mode", "MySQL is not available in this build; falling back to SQLite")
            print("MySQL server is not available in this environment. Using SQLite instead.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file. Returns True on success."""
        db_manager.db_path = DATABASE_PATH
        db_manager.reset_pool()
        self.mode = "sqlite"
        log_system_event("db_mode", f"SQLite mode active: {DATABASE_PATH}")
        return True


db_mode_manager = DatabaseModeManager()
