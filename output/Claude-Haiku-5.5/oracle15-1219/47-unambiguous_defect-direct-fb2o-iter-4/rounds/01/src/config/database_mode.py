"""Database mode selection. SQLite is the default (and bundled) backend."""


class DatabaseModeManager:
    """Keeps track of the active database backend mode."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self._mode = self.SQLITE
        self.supported_modes = (self.SQLITE,)

    @property
    def mode(self):
        return self._mode

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend and return its name.

        Only SQLite is available in this build, so every request falls back to it.
        """
        self._mode = self.SQLITE
        return self._mode

    def switch_to_sqlite(self):
        self._mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
