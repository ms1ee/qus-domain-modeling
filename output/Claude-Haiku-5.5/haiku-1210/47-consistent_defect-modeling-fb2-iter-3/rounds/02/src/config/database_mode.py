"""Database mode selection. SQLite is the default (and currently only) backend."""
from config.settings import DATABASE_PATH
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"
MYSQL_MODE = "mysql"


class DatabaseModeManager:
    """Chooses and switches the database backend."""

    def __init__(self):
        self.current_mode = None
        self.supported_modes = (SQLITE_MODE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        MySQL is not available in this environment, so SQLite is used
        whenever MySQL is requested.
        """
        if prefer_sqlite:
            mode = SQLITE_MODE
        else:
            log_system_event("database mode", "MySQL requested but unavailable; using SQLite")
            mode = SQLITE_MODE
        self.current_mode = mode
        log_system_event("database mode", f"selected mode: {mode}")
        return mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file and make sure the schema exists."""
        from utils.database import db_manager, init_database

        db_manager.db_path = DATABASE_PATH
        db_manager.reset_pool()
        self.current_mode = SQLITE_MODE
        return init_database(verbose=False)


db_mode_manager = DatabaseModeManager()
