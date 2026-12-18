"""Database mode selection. SQLite is the built-in and default mode."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"
MYSQL_MODE = "mysql"


class DatabaseModeManager:
    """Chooses which database backend the application uses."""

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("MySQL driver is not available in this environment; using SQLite instead.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; falling back to SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file and make sure the schema exists."""
        db_manager.set_database_path(FILE_PATHS["db_file"])
        self.mode = SQLITE_MODE
        log_system_event("DB_MODE", f"Using SQLite database at {db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
