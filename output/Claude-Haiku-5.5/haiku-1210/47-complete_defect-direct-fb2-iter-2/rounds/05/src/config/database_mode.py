"""Database mode selection. SQLite is the default and only available mode here."""
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None
        self.available_modes = [self.SQLITE]

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode. SQLite is used by default.

        If MySQL is requested but no MySQL server is available, the system
        falls back to SQLite and records the event in the system log.
        """
        if not prefer_sqlite:
            log_system_event(
                "DB_MODE",
                "MySQL is not available in this environment; falling back to SQLite",
            )
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active database mode to SQLite."""
        self.current_mode = self.SQLITE
        log_system_event("DB_MODE", "switched to SQLite")
        return True

    def get_current_mode(self) -> str:
        return self.current_mode or self.SQLITE


db_mode_manager = DatabaseModeManager()
