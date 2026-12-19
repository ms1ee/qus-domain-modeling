"""Database mode selection. SQLite is the default (and currently only) backend."""

from config.settings import DEFAULT_DB_PATH
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses which database backend the system uses."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. MySQL is not available here, so SQLite is used."""
        if not prefer_sqlite:
            print("[INFO] MySQL server is not available in this environment; using SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self) -> str:
        """Point the database manager at the default SQLite file."""
        db_manager.db_path = DEFAULT_DB_PATH
        self.current_mode = self.SQLITE
        log_system_event("database_mode", f"sqlite database at {db_manager.db_path}")
        return self.SQLITE


db_mode_manager = DatabaseModeManager()
