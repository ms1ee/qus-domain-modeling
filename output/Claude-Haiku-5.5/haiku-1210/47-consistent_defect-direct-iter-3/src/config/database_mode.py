"""Database backend selection. SQLite is the only backend available in this build."""
import threading

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self._mode = self.SQLITE
        self._lock = threading.Lock()

    @property
    def mode(self):
        return self._mode

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name ('sqlite')."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "MySQL backend is unavailable in this build; using SQLite.")
        self.switch_to_sqlite()
        return self._mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file. Returns True if the connection works."""
        with self._lock:
            db_manager.db_path = FILE_PATHS["db_file"]
            self._mode = self.SQLITE
            connected = db_manager.test_connection()
        if connected:
            log_system_event("DB_MODE", f"SQLite database active: {FILE_PATHS['db_file']}")
        return connected


db_mode_manager = DatabaseModeManager()
