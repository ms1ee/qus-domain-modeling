"""Database mode selection.

Only the SQLite backend is available because the program relies on the
Python standard library (no MySQL driver is bundled). The manager keeps the
selection logic in one place so another backend can be plugged in later.
"""

from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self._mode = self.SQLITE

    @property
    def current_mode(self):
        return self._mode

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if prefer_sqlite:
            self._mode = self.SQLITE
        else:
            log_system_event("database mode", "MySQL driver unavailable; falling back to SQLite")
            self._mode = self.SQLITE
        log_system_event("database mode selected", self._mode)
        return self._mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self._mode = self.SQLITE
        log_system_event("database mode switched", self._mode)
        return True


db_mode_manager = DatabaseModeManager()
