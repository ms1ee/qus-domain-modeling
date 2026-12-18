"""Database mode selection (SQLite by default)."""
import os

from config.database import DATABASE_CONFIG
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    def __init__(self):
        self.mode = "sqlite"

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        Only SQLite is available in this build; other preferences fall back to it.
        """
        if not prefer_sqlite:
            log_system_event(
                "DB_MODE",
                "Requested database mode is unavailable; falling back to SQLite",
            )
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database manager at the configured SQLite file.

        Returns True on success, False if the database cannot be prepared.
        """
        from utils.database import DatabaseError, db_manager

        path = DATABASE_CONFIG["sqlite"]["path"]
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        except OSError as exc:
            log_error("DB_MODE", f"cannot create database directory: {exc}")
            return False
        db_manager.db_path = path
        try:
            db_manager.init_tables()
        except DatabaseError:
            log_error("DB_MODE", f"cannot initialize schema at {path}")
            return False
        self.mode = "sqlite"
        log_system_event("DB_MODE", f"Using SQLite database at {path}")
        return True


db_mode_manager = DatabaseModeManager()
