"""Database mode selection. SQLite is the default (and currently only) mode."""
from config.settings import DB_FILE
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self.message = ""

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name."""
        if not prefer_sqlite:
            self.message = "MySQL is not available in this environment; using SQLite."
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        db_manager.db_path = str(DB_FILE)
        self.current_mode = self.SQLITE
        log_system_event("database_mode", f"mode=sqlite file={db_manager.db_path}")
        return True


db_mode_manager = DatabaseModeManager()
