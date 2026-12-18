"""Database mode selection. SQLite is the default (and currently only available) backend."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Chooses and applies the database backend."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return the name of the mode in use."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment. Falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        from utils.database import db_manager

        db_manager.db_path = FILE_PATHS["database_file"]
        db_manager.reset_pool()
        self.current_mode = "sqlite"
        return True


db_mode_manager = DatabaseModeManager()
