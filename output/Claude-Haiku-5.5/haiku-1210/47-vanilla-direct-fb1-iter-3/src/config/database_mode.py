"""Database mode selection. This environment uses SQLite as the database engine."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Selects and activates the database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. SQLite is the only available engine, so it is always used."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "Another engine was requested but is unavailable; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file. Returns True on success."""
        db_manager.set_db_path(FILE_PATHS["db_file"])
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", f"SQLite mode active: {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
