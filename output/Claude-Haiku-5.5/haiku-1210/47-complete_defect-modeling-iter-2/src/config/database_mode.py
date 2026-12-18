"""Database mode selection. Only the SQLite backend is available in this environment."""
from config.settings import DB_FILE
from utils.database import db_manager


class DatabaseModeManager:
    """Chooses and switches the active database mode."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            print("MySQL is not available in this environment; using SQLite instead.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self) -> bool:
        """Point the database manager at the SQLite database file."""
        db_manager.db_path = DB_FILE
        self.mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
