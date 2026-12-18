"""Database mode selection for the application."""

from config.database import DATABASE_CONFIG
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self._mode = None

    @property
    def mode(self):
        return self._mode

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if prefer_sqlite:
            chosen = "sqlite"
        else:
            log_system_event(
                "DATABASE_MODE",
                "MySQL requested but no server or driver is available; using SQLite",
            )
            chosen = "sqlite"
        return self._activate(chosen)

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite. Returns True on success."""
        self._activate("sqlite")
        return True

    def _activate(self, mode):
        db_manager.db_path = DATABASE_CONFIG["sqlite"]["path"]
        self._mode = mode
        log_system_event("DATABASE_MODE", f"active mode={mode}, path={db_manager.db_path}")
        return mode


db_mode_manager = DatabaseModeManager()
