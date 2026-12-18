"""Database mode selection. SQLite is the supported mode in this build."""
from config.settings import DB_PATH
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("[Database] MySQL is not available in this environment; falling back to SQLite.")
            log_system_event("database mode", "MySQL requested but unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the shared database manager at the SQLite file."""
        from utils.database import db_manager
        db_manager.db_path = DB_PATH
        self.current_mode = self.SQLITE
        log_system_event("database mode", f"SQLite selected: {DB_PATH}")


db_mode_manager = DatabaseModeManager()
