"""Database mode selection.

This build uses SQLite (Python sqlite3). No MySQL server is configured, so the
manager always resolves to SQLite.
"""


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode to use and return its name."""
        # Only SQLite is available in this build, regardless of preference.
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite."""
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
