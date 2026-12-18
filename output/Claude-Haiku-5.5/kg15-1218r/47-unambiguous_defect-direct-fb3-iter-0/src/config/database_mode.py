"""Database mode selection. Only SQLite is available in this environment."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available here, so SQLite is always used."""
        if not prefer_sqlite:
            print("[Database] MySQL is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and verify the connection."""
        db_manager.close_all()
        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", f"SQLite mode active: {db_manager.db_path}")
        return db_manager.test_connection()


db_mode_manager = DatabaseModeManager()
