"""Database mode selection (SQLite is the only available engine)."""
from utils.database import db_manager
from config.settings import FILE_PATHS


class DatabaseModeManager:
    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            print("[INFO] MySQL driver is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        db_manager.db_path = FILE_PATHS["sqlite_db"]
        self.mode = "sqlite"
        return True


db_mode_manager = DatabaseModeManager()
