"""Database mode selection. SQLite is the default (and only locally available) backend."""
from config.settings import FILE_PATHS
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"
MYSQL_MODE = "mysql"


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    def __init__(self):
        self.mode = SQLITE_MODE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available without a server, so SQLite is used as fallback."""
        if prefer_sqlite:
            self.mode = SQLITE_MODE
        else:
            log_system_event(
                "database_mode",
                "MySQL requested but no MySQL server/driver is configured; falling back to SQLite",
            )
            self.mode = SQLITE_MODE
        log_system_event("database_mode", f"selected mode: {self.mode}")
        return self.mode

    def switch_to_sqlite(self):
        """Switch to the SQLite backend.

        The currently configured SQLite file is kept. Only when no path is configured is the
        default data file used, so an explicitly configured database is never silently replaced.
        """
        from utils.database import db_manager

        try:
            if not db_manager.db_path:
                db_manager.db_path = FILE_PATHS["db_file"]
            self.mode = SQLITE_MODE
            log_system_event("database_mode", f"using sqlite at {db_manager.db_path}")
            return True
        except Exception as exc:  # defensive: never crash on mode switch
            log_system_event("database_mode", f"switch to sqlite failed: {exc}")
            return False


db_mode_manager = DatabaseModeManager()
