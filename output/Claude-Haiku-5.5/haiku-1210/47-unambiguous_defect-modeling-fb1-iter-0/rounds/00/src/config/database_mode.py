"""Database mode selection. This build always uses SQLite (no MySQL server)."""


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. SQLite is the only supported mode."""
        # MySQL is not available in this environment, so SQLite is always used.
        self.mode = self.SQLITE
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite."""
        self.mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
