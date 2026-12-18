"""Database mode selection. SQLite is used because no MySQL server is available."""
from config.database import DATABASE_CONFIG
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses the database backend used by the application."""

    def __init__(self):
        self.mode = "sqlite"

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("MySQL driver is not available in this environment. Falling back to SQLite.")
            log_system_event("database mode", "MySQL requested but unavailable; using SQLite")
        self.switch_to_sqlite()
        print(f"Database mode: {self.mode.upper()}")
        return self.mode

    def switch_to_sqlite(self):
        """Switch the application to the SQLite database file."""
        from utils.database import db_manager  # imported lazily to avoid circular imports

        self.mode = "sqlite"
        db_manager.db_path = DATABASE_CONFIG["sqlite_path"]
        log_system_event("database mode", f"using SQLite database {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
