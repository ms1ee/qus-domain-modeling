"""Database mode selection. SQLite is the default (and currently only available) mode."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Selects and switches the database backend used by the application."""

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment. Falling back to SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the default SQLite database file."""
        from utils.database import db_manager
        db_manager.db_path = FILE_PATHS["db_file"]
        self.mode = "sqlite"
        return True


db_mode_manager = DatabaseModeManager()
