"""Database mode selection. SQLite is the active backend in this environment."""


class DatabaseModeManager:
    """Keeps track of which database backend is in use."""

    SQLITE = "sqlite"

    def __init__(self):
        self._mode = None
        self._reason = ""

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available, so SQLite is used."""
        if prefer_sqlite:
            self._mode = self.SQLITE
            self._reason = "SQLite selected as the default database mode."
        else:
            self._mode = self.SQLITE
            self._reason = "MySQL server is not available; falling back to SQLite."
        return self._mode

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self._mode = self.SQLITE
        self._reason = "Switched to SQLite."
        return self._mode

    @property
    def mode(self):
        return self._mode or self.SQLITE

    @property
    def reason(self):
        return self._reason


db_mode_manager = DatabaseModeManager()
