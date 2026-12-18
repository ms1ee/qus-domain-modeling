"""Database mode selection. Only the SQLite mode is available in this build."""
import threading

from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self._lock = threading.Lock()
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return the active mode name."""
        with self._lock:
            if not prefer_sqlite:
                log_system_event(
                    "database_mode",
                    "MySQL requested but no MySQL server is available; using SQLite",
                )
            self.current_mode = self.SQLITE
        log_system_event("database_mode", f"Active database mode: {self.current_mode}")
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite and return the mode name."""
        with self._lock:
            self.current_mode = self.SQLITE
        log_system_event("database_mode", "Switched to SQLite mode")
        return self.current_mode


db_mode_manager = DatabaseModeManager()
