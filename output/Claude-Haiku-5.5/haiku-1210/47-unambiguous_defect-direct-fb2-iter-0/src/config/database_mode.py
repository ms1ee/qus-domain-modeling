"""Database mode selection. SQLite is the only backend available in this build."""
from config.settings import FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

SQLITE_MODE = "sqlite"


class DatabaseModeManager:
    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name or None on failure."""
        if not prefer_sqlite:
            log_system_event("database_mode",
                             "Non-SQLite backend requested but not available; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the default SQLite file and create tables."""
        try:
            db_manager.db_path = FILE_PATHS["db_file"]
            db_manager.close_all()
            ok = init_database()
        except Exception as exc:  # defensive: never crash on mode switching
            log_error("switch_to_sqlite", repr(exc))
            ok = False
        self.current_mode = SQLITE_MODE if ok else None
        log_system_event("database_mode", f"sqlite ready={ok} path={db_manager.db_path}")
        return ok


db_mode_manager = DatabaseModeManager()
