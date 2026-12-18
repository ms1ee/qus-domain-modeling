"""Database mode selection. This build uses SQLite because no MySQL server is available."""


class DatabaseModeManager:
    """Tracks which database backend is active."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = self.SQLITE
        self.supported_modes = (self.SQLITE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name in use."""
        if not prefer_sqlite:
            print("Note: MySQL is not available in this environment; falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
