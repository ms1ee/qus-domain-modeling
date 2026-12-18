"""Database mode selection. SQLite is the only backend available in this build."""

from config.settings import FILE_PATHS
from utils.database import db_manager, init_database


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("MySQL is not available in this environment. Falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and make sure the schema exists."""
        db_manager.close_all()
        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        init_database()
        return True


db_mode_manager = DatabaseModeManager()
