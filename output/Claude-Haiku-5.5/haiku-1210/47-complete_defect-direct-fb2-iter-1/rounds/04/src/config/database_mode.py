"""Database mode selection (SQLite is the supported mode in this environment)."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self.supported_modes = (self.SQLITE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return the active mode name (or None on failure)."""
        if not prefer_sqlite:
            log_system_event("database_mode", "MySQL is not available; falling back to SQLite")
            print("MySQL is not available in this environment. Using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and make sure the schema exists."""
        try:
            db_manager.set_db_path(FILE_PATHS["db_path"])
            db_manager.init_database()
            self.current_mode = self.SQLITE
            log_system_event("database_mode", f"SQLite active at {db_manager.db_path}")
            return True
        except Exception as exc:  # noqa: BLE001
            log_error("switch_to_sqlite", str(exc))
            self.current_mode = None
            return False


db_mode_manager = DatabaseModeManager()
