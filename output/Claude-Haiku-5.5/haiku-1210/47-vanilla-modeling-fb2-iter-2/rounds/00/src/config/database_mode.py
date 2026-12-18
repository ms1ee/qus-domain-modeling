"""Database mode selection. SQLite is the only backend available in this environment."""
import threading

from config import settings
from utils.database import db_manager


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self._lock = threading.Lock()

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend and return the active mode name."""
        if not prefer_sqlite:
            print("MySQL driver is not available in this environment; falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file."""
        with self._lock:
            db_manager.use_sqlite(settings.DB_FILE)
            self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
