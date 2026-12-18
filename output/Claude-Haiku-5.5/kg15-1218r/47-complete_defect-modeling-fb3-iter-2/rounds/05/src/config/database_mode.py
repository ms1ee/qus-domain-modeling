"""Database mode selection. SQLite is the only backend available in this build."""
from utils.logger import log_system_event


class DatabaseModeManager:
    """Selects and tracks the active database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database backend. MySQL is not available, so SQLite is used."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL is unavailable; falling back to SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self.mode = self.SQLITE
        log_system_event("DB_MODE", "active database mode: sqlite")
        return True


db_mode_manager = DatabaseModeManager()
