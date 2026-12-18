"""Database mode selection.

SQLite is the default mode. MySQL would require a third-party driver, which
is not part of this project, so the manager always falls back to SQLite.
"""
from config import settings


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None
        self.notice = ""

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return the active mode name."""
        if not prefer_sqlite:
            self.notice = ("MySQL support needs a third-party driver that is not installed; "
                           "using SQLite instead.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and mark the mode."""
        from utils.database import db_manager
        db_manager.db_path = str(settings.SQLITE_DB_PATH)
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
