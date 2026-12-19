"""Database mode selection. SQLite is the default (and only available) mode in this build."""

from config.settings import SQLITE_DB_PATH


class DatabaseModeManager:
    """Keeps track of the active database mode and points the database layer at it."""

    MODE_SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self.db_path = SQLITE_DB_PATH

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available here, so SQLite is used."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment. Falling back to SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Switch the database layer to the SQLite database file."""
        from utils.database import db_manager  # imported lazily to avoid circular imports

        self.current_mode = self.MODE_SQLITE
        self.db_path = SQLITE_DB_PATH
        db_manager.set_db_path(self.db_path)
        return self.current_mode


db_mode_manager = DatabaseModeManager()
