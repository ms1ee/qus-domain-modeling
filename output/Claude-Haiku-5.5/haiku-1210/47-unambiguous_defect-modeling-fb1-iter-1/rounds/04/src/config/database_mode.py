"""Database backend selection. SQLite is the supported backend in this build."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend and return its name."""
        if not prefer_sqlite:
            print("MySQL is not available in this environment; using SQLite instead.")
        self.mode = self.SQLITE
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the default SQLite file. Returns connection status."""
        from utils.database import db_manager
        db_manager.close_all()
        db_manager.db_path = FILE_PATHS["db_file"]
        self.mode = self.SQLITE
        return db_manager.test_connection()

    def get_mode(self):
        return self.mode


db_mode_manager = DatabaseModeManager()
