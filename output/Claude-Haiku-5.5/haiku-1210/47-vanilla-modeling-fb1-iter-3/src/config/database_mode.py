"""Database mode selection. Only SQLite is available in this environment."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("[INFO] MySQL driver is not available in this environment; using SQLite instead.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Point the database manager at the local SQLite file."""
        from utils.database import db_manager

        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        return self.SQLITE


db_mode_manager = DatabaseModeManager()
