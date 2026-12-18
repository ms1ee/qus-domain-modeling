"""Database mode selection. SQLite is the supported mode in this environment."""
from config.settings import DB_MODE, DB_PATH


class DatabaseModeManager:
    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.mode = DB_MODE
        self.db_path = DB_PATH

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("MySQL is not available in this environment. Falling back to SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Activate SQLite mode and point the database manager at the SQLite file."""
        from utils.database import db_manager

        self.mode = "sqlite"
        self.db_path = DB_PATH
        db_manager.db_path = DB_PATH
        return True


db_mode_manager = DatabaseModeManager()
