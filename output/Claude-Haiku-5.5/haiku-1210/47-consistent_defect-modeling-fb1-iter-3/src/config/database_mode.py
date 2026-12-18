"""Database mode selection. SQLite is the only database backend available in this build."""
import threading

from config.settings import SQLITE_DB_PATH
from utils.database import db_manager, init_database
from utils.logger import log_system_event


class DatabaseModeManager:
    """Selects and switches the active database mode."""

    def __init__(self):
        self._mode = None
        self._lock = threading.Lock()

    @property
    def mode(self):
        return self._mode

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            message = "MySQL is not available in this environment; using SQLite instead."
            print(f"Notice: {message}")
            log_system_event("DB_MODE", message)
        self.switch_to_sqlite()
        return self._mode

    def switch_to_sqlite(self) -> bool:
        """Point the database layer at the SQLite file and make sure the schema exists."""
        with self._lock:
            db_manager.db_path = SQLITE_DB_PATH
            db_manager.reset_pool()
            ok = init_database()
            if ok:
                self._mode = "sqlite"
            log_system_event("DB_MODE", f"SQLite mode active at {SQLITE_DB_PATH} (ready={ok})")
            return ok


db_mode_manager = DatabaseModeManager()
