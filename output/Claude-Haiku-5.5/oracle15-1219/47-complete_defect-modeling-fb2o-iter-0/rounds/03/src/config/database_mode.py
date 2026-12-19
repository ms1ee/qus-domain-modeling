"""Database mode selection. SQLite is the default and currently the only available backend."""


class DatabaseModeManager:
    """Keeps track of which database backend is active."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = self.SQLITE
        self.available_modes = [self.SQLITE]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Falls back to SQLite when MySQL is not available."""
        if prefer_sqlite:
            return self.switch_to_sqlite()
        print("MySQL server is not available in this environment; falling back to SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Activate SQLite mode and return the mode name."""
        self.current_mode = self.SQLITE
        return self.current_mode


db_mode_manager = DatabaseModeManager()
