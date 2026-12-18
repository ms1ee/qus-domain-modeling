"""Database mode selection. SQLite is the supported backend in this environment."""
from config.settings import SQLITE_DB_PATH


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment; falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the default SQLite file."""
        from utils.database import db_manager
        db_manager.set_db_path(SQLITE_DB_PATH)
        self.current_mode = self.MODE_SQLITE
        return True


db_mode_manager = DatabaseModeManager()
