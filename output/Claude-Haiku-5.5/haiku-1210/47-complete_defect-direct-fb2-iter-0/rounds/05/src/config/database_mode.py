"""Database backend selection. SQLite is the only backend available in this environment."""
import threading

from config import settings
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Tracks and selects the active database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self._lock = threading.Lock()

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name ('sqlite')."""
        with self._lock:
            if not prefer_sqlite:
                log_system_event("DB_MODE", "MySQL is not available in this environment; using SQLite")
            self.current_mode = settings.DB_MODE or self.SQLITE
            return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite and reset pooled connections. Returns True."""
        with self._lock:
            db_manager.close_all()
            db_manager.db_path = settings.FILE_PATHS["database"]
            self.current_mode = self.SQLITE
        log_system_event("DB_MODE", f"switched to sqlite at {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
