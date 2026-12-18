"""Database mode selection. SQLite is the only mode available in this build."""
from config import settings
from utils.database import db_manager


class DatabaseModeManager:
    """Selects and switches the active database mode."""

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Choose the database mode. MySQL is not available, so SQLite is used."""
        if prefer_sqlite:
            return self.switch_to_sqlite()
        print("MySQL is not available in this environment. Falling back to SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self) -> str:
        """Activate SQLite mode using the configured database file."""
        db_manager.db_path = settings.DB_PATH
        self.current_mode = "sqlite"
        return self.current_mode


db_mode_manager = DatabaseModeManager()
