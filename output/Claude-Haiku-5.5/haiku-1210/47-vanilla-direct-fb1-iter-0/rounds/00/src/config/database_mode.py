"""Database mode selection. SQLite is the only backend available in this build."""

from config.database import DATABASE_CONFIG
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name ('sqlite')."""
        if not prefer_sqlite:
            log_system_event(
                "DB_MODE",
                "MySQL requested but no MySQL driver is available; falling back to SQLite",
            )
            print("[DB] MySQL is not available in this environment. Falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode or "sqlite"

    def switch_to_sqlite(self):
        """Activate the SQLite backend and make sure the schema exists."""
        from utils.database import db_manager, init_database

        db_manager.close_all()
        db_manager.db_path = DATABASE_CONFIG["sqlite_path"]
        ok = init_database()
        if ok:
            self.current_mode = "sqlite"
        else:
            log_error("DB_MODE", "SQLite initialization failed")
        return ok


db_mode_manager = DatabaseModeManager()
