"""Database mode selection.

The program talks to SQLite through the Python standard library. MySQL is
listed in the configuration for documentation purposes, but no MySQL server
is available, so SQLite is always the selected mode.
"""
import threading


class DatabaseModeManager:
    """Keeps track of the active database mode."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self._lock = threading.Lock()
        self.mode = "sqlite"

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        When prefer_sqlite is False the MySQL server would be preferred, but it is
        not available in this environment, so the manager falls back to SQLite.
        """
        with self._lock:
            self.mode = "sqlite"
            return self.mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite. Returns True on success."""
        with self._lock:
            self.mode = "sqlite"
            return True


db_mode_manager = DatabaseModeManager()
