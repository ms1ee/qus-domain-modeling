"""Database mode selection. This build supports SQLite only (no MySQL server available)."""


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self.available_modes = [self.SQLITE]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        # Only SQLite is available; the preference flag is accepted for interface compatibility.
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch to SQLite mode. Returns True on success."""
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
