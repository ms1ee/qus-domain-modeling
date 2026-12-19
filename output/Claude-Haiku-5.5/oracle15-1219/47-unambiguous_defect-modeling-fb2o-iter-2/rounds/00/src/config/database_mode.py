"""Database mode selection. SQLite is the only mode available in this environment."""
from config.settings import DATABASE_PATH
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None
        self.supported_modes = (self.SQLITE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("Note: MySQL is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        db_manager.set_db_path(DATABASE_PATH)
        self.mode = self.SQLITE
        log_system_event("database_mode", f"mode=sqlite path={DATABASE_PATH}")
        return True


db_mode_manager = DatabaseModeManager()
