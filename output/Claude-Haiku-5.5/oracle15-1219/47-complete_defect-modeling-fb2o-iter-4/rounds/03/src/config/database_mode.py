"""Database mode selection (SQLite is the only available mode)."""
from config.settings import DB_PATH, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Selects and switches the active database mode."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None
        self.supported_modes = (self.SQLITE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name (or None on failure)."""
        if not prefer_sqlite:
            log_system_event(
                "database_mode",
                "MySQL was requested but no MySQL server is configured; using SQLite",
            )
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the database manager to the SQLite file. Returns True on success."""
        try:
            ensure_directories()
            db_manager.db_path = DB_PATH
            db_manager.close_all()
            self.current_mode = self.SQLITE
            log_system_event("database_mode", f"SQLite mode active: {DB_PATH}")
            return True
        except Exception as exc:  # defensive: never crash on mode switching
            log_error("switch_to_sqlite", repr(exc))
            self.current_mode = None
            return False


db_mode_manager = DatabaseModeManager()
