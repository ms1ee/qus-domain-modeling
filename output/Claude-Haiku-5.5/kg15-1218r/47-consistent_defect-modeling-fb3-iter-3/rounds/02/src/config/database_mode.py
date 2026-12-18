"""Database mode selection.

Only the SQLite backend is available in this environment (no MySQL server),
so every mode preference falls back to SQLite.
"""

from config.settings import DATABASE


class DatabaseModeManager:
    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self._mode = None

    @property
    def current_mode(self):
        return self._mode or DATABASE["mode"]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        Requests for other backends (e.g. MySQL) fall back to SQLite because
        no other server is available.
        """
        self._mode = "sqlite"
        DATABASE["mode"] = self._mode
        return self._mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite. Returns True on success."""
        self._mode = "sqlite"
        DATABASE["mode"] = self._mode
        return True


db_mode_manager = DatabaseModeManager()
