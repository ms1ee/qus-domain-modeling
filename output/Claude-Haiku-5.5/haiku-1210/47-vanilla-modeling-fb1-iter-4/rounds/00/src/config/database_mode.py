"""Database mode selection. Only the SQLite mode is available in this build."""
from utils.database import db_manager
from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Selects and switches the active database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name ('sqlite')."""
        if not prefer_sqlite:
            print("Note: MySQL is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the local SQLite file."""
        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
