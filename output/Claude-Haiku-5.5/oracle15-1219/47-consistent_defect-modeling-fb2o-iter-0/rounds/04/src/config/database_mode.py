"""Database backend selection. SQLite is the only backend available in this build."""

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return the active mode name."""
        if not prefer_sqlite:
            log_system_event("database_mode", "MySQL server not available; falling back to SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file. Returns True on success."""
        try:
            db_manager.set_db_path(FILE_PATHS["db_file"])
        except Exception as exc:  # defensive: never crash on mode switch
            log_error("database_mode", f"cannot switch to SQLite: {exc}")
            return False
        self.mode = self.SQLITE
        log_system_event("database_mode", f"active mode sqlite ({FILE_PATHS['db_file']})")
        return True


db_mode_manager = DatabaseModeManager()
