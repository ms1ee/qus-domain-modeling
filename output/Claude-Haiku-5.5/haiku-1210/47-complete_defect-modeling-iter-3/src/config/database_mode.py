"""Database mode selection.

This build uses SQLite (Python's sqlite3 module) as the database engine.
Requests for another engine fall back to SQLite with a notice.
"""
from config.settings import FILE_PATHS

SQLITE_MODE = "sqlite"


class DatabaseModeManager:
    def __init__(self):
        self.mode = None
        self.sqlite_path = FILE_PATHS["db_file"]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return the active mode name."""
        if not prefer_sqlite:
            print("[Database] MySQL is not available in this environment; using SQLite instead.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the shared database manager at the SQLite database file."""
        from utils.database import db_manager  # local import avoids import cycles

        db_manager.db_path = self.sqlite_path
        self.mode = SQLITE_MODE
        return True


db_mode_manager = DatabaseModeManager()
