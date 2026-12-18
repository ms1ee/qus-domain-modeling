"""Database mode selection. SQLite is the default (and currently only) mode."""
from config.settings import FILE_PATHS
from utils.database import db_manager


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("[Database] MySQL is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        db_manager.db_path = FILE_PATHS["db_file"]
        db_manager.close_all()
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
