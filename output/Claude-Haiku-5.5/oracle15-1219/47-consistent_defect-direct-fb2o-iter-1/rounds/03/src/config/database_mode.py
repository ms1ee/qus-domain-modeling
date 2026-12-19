"""Database mode selection and switching."""
import threading

from config.settings import FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses the database backend. Only SQLite is available because only the
    Python standard library is allowed (no MySQL driver)."""

    MODE_SQLITE = "sqlite"

    def __init__(self):
        self.mode = None
        self._lock = threading.Lock()

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name, or None on failure."""
        if not prefer_sqlite:
            print("MySQL is not available in this build. Falling back to SQLite.")
        if self.switch_to_sqlite():
            return self.MODE_SQLITE
        return None

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and prepare the schema."""
        with self._lock:
            db_manager.close_all()
            db_manager.db_path = FILE_PATHS["sqlite_db"]
            if not db_manager.test_connection():
                log_error("switch_to_sqlite", f"cannot open {db_manager.db_path}")
                self.mode = None
                return False
            try:
                db_manager.initialize_schema()
            except DatabaseError as exc:
                log_error("switch_to_sqlite", str(exc))
                self.mode = None
                return False
            self.mode = self.MODE_SQLITE
            log_system_event("DATABASE_MODE", f"using SQLite database {db_manager.db_path}")
            return True


db_mode_manager = DatabaseModeManager()
