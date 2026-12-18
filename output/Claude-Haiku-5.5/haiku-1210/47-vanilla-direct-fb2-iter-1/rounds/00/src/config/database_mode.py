"""Database mode selection. SQLite is the default and the only bundled backend."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("[DB] MySQL server is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        from utils.database import db_manager

        db_manager.reset_pool()
        db_manager.db_path = FILE_PATHS["database"]
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
