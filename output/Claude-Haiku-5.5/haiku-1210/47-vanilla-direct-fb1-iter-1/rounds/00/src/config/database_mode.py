"""Database mode selection. This build uses SQLite only."""


class DatabaseModeManager:
    """Tracks which database backend is active."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Return the active database mode. SQLite is always used in this build."""
        if not prefer_sqlite:
            print("Note: MySQL is not available in this build; using SQLite.")
        self.mode = self.SQLITE
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self.mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
