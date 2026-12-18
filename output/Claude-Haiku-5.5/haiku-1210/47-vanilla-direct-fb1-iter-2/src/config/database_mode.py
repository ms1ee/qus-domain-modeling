"""Database mode selection. MySQL is not available here, so SQLite is the active backend."""
from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses and switches the database backend."""

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode and return its name ("sqlite")."""
        if not prefer_sqlite:
            log_system_event(
                "database_mode",
                "MySQL is not available in this environment; falling back to SQLite",
            )
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Point the database manager at the SQLite file and verify the connection."""
        if db_manager.db_path != FILE_PATHS["db_file"]:
            db_manager.db_path = FILE_PATHS["db_file"]
        connected = db_manager.test_connection()
        self.current_mode = "sqlite"
        if connected:
            log_system_event("database_mode", f"SQLite active: {db_manager.db_path}")
        else:
            log_error("database_mode", f"SQLite connection failed: {db_manager.db_path}")
        return connected


db_mode_manager = DatabaseModeManager()
