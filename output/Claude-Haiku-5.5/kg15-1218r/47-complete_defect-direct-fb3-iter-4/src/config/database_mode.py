"""Database mode selection. SQLite is the default and only available backend."""
from utils.logger import log_system_event


class DatabaseModeManager:
    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.current_mode = "sqlite"

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if prefer_sqlite:
            mode = "sqlite"
        else:
            log_system_event(
                "database_mode",
                "MySQL is unavailable without third-party drivers; falling back to SQLite",
            )
            mode = "sqlite"
        self.current_mode = mode
        log_system_event("database_mode", f"active mode: {mode}")
        return mode

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite."""
        self.current_mode = "sqlite"
        log_system_event("database_mode", "switched to SQLite")
        return True

    def is_sqlite(self):
        return self.current_mode == "sqlite"


db_mode_manager = DatabaseModeManager()
