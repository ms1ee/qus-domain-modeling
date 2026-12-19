"""Database mode selection. SQLite is the default database mode."""
from config.settings import DATABASE_PATH


class DatabaseModeManager:
    """Tracks which database backend is active."""

    MODE_SQLITE = "sqlite"

    def __init__(self):
        self.mode = None
        self.db_path = DATABASE_PATH

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. No MySQL server is available, so SQLite is used."""
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Activate SQLite mode and return the mode name."""
        self.mode = self.MODE_SQLITE
        self.db_path = DATABASE_PATH
        return self.mode


db_mode_manager = DatabaseModeManager()
db_mode_manager.select_database_mode(prefer_sqlite=True)
