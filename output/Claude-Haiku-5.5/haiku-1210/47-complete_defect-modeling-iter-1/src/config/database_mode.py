"""Database mode selection. SQLite is the supported backend in this build."""
import threading

from config.settings import FILE_PATHS
from utils.database import db_manager

MODE_SQLITE = "sqlite"


class DatabaseModeManager:
    """Selects and switches the active database backend."""

    def __init__(self):
        self.mode = None
        self._lock = threading.Lock()

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend and return the active mode name."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment. Using SQLite instead.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file. Returns True if the connection works."""
        with self._lock:
            db_manager.db_path = FILE_PATHS["db_file"]
            connected = db_manager.test_connection()
            self.mode = MODE_SQLITE
        return connected

    def get_mode(self):
        """Return the name of the active database mode."""
        return self.mode


db_mode_manager = DatabaseModeManager()
