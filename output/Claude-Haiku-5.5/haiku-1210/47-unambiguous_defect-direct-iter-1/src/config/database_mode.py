"""Database mode selection.

SQLite (Python sqlite3) is the default and currently the only available
backend, because no MySQL server is available in this deployment.
"""


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None
        self.available_modes = [self.MODE_SQLITE]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        When MySQL is requested but unavailable, the manager falls back to SQLite.
        """
        if prefer_sqlite:
            self.current_mode = self.MODE_SQLITE
        else:
            # MySQL is not available in this deployment; fall back to SQLite.
            self.current_mode = self.MODE_SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite."""
        self.current_mode = self.MODE_SQLITE
        return True


db_mode_manager = DatabaseModeManager()
db_mode_manager.select_database_mode(prefer_sqlite=True)
