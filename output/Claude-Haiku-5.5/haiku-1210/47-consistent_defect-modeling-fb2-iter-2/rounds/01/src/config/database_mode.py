"""Database mode selection. SQLite is the only backend available in this build."""
from utils.logger import log_system_event

SQLITE_MODE = "sqlite"


class DatabaseModeManager:
    """Keeps track of the active database backend."""

    def __init__(self):
        self.current_mode = SQLITE_MODE
        self.supported_modes = (SQLITE_MODE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available, so SQLite is used."""
        if not prefer_sqlite:
            print("[WARNING] MySQL is not available in this environment; using SQLite.")
        self.current_mode = SQLITE_MODE
        log_system_event("database_mode", f"mode={self.current_mode}")
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self.current_mode = SQLITE_MODE
        log_system_event("database_mode_switch", "mode=sqlite")
        return True


db_mode_manager = DatabaseModeManager()
