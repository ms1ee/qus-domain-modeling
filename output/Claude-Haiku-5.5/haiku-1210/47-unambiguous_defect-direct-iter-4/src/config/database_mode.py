"""Database mode selection. SQLite is the default (and currently only) backend."""
from config import settings
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses the database backend and points the database manager at it."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode. Returns the mode name in use."""
        if not prefer_sqlite:
            log_system_event("DB_MODE", "Requested non-SQLite backend is unavailable; using SQLite")
            print("Note: MySQL is not available in this environment. Using SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self) -> bool:
        """Switch to the SQLite database file and make sure the tables exist."""
        try:
            db_manager.db_path = str(settings.DB_FILE)
            self.mode = self.SQLITE
            ok = db_manager.create_tables()
            log_system_event("DB_MODE", f"SQLite mode active: {db_manager.db_path}")
            return ok
        except Exception as exc:  # defensive: never crash on startup
            log_error("DB_MODE", str(exc))
            return False


db_mode_manager = DatabaseModeManager()
