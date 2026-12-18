"""Database mode selection. SQLite is the database backend available in this build."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    """Keeps track of the active database mode and switches connections accordingly."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name ('sqlite')."""
        if not prefer_sqlite:
            log_system_event("database_mode", "MySQL is not available in this build; using SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the database layer to the SQLite database file. Returns True if connectable."""
        db_manager.set_db_path(FILE_PATHS["db_file"])
        self.mode = self.SQLITE
        connected = db_manager.test_connection()
        log_system_event("database_mode",
                         f"mode=sqlite path={db_manager.db_path} connected={connected}")
        return connected


db_mode_manager = DatabaseModeManager()
