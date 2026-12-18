"""Database mode selection. This build uses SQLite (no MySQL server is available)."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Return the active database mode. SQLite is always selected in this environment."""
        if not prefer_sqlite:
            print("MySQL is not available in this environment. Falling back to SQLite.")
        self.mode = self.MODE_SQLITE
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the default SQLite file."""
        from utils.database import db_manager

        db_manager.db_path = FILE_PATHS["db_file"]
        db_manager.close_all()
        self.mode = self.MODE_SQLITE
        return True


db_mode_manager = DatabaseModeManager()
