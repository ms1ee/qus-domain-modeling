"""Database backend selection. MySQL is not available here, so SQLite is the active backend."""
from utils.database import db_manager
from config.settings import DB_PATH


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Choose the database backend and return its name."""
        # SQLite is the default and only supported backend in this environment.
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Activate the SQLite backend using the configured database file."""
        db_manager.db_path = DB_PATH
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
