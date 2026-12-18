"""Database mode selection (SQLite by default)."""
from config.database import DATABASE_CONFIG
from utils.logger import log_system_event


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
        """Point the database manager at the configured SQLite file."""
        from utils.database import db_manager

        path = DATABASE_CONFIG["sqlite"]["path"]
        db_manager.db_path = path
        db_manager.init_tables()
        self.mode = "sqlite"
        log_system_event("DB_MODE", f"Using SQLite database at {path}")
        return True


db_mode_manager = DatabaseModeManager()
