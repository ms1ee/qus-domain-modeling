"""Database mode selection. SQLite is the default and only available mode."""
from config.settings import DB_FILE
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Chooses and switches the database backend."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("Note: MySQL is not available in this environment. Falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file. Returns True on success."""
        db_manager.db_path = DB_FILE
        self.current_mode = "sqlite"
        log_system_event("DATABASE_MODE", f"Using SQLite database at {DB_FILE}")
        return True


db_mode_manager = DatabaseModeManager()
