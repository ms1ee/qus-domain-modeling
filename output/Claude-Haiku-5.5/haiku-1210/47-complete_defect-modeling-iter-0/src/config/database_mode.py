"""Database mode selection. SQLite is the default backend in this build."""
from utils.logger import log_system_event


class DatabaseModeManager:
    """Tracks which database backend is active."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is unavailable here, so SQLite is always used."""
        if prefer_sqlite:
            log_system_event("DB_MODE", "SQLite selected as the database mode")
        else:
            log_system_event("DB_MODE", "MySQL is not available in this environment; using SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", "Database mode set to SQLite")
        return True


db_mode_manager = DatabaseModeManager()
