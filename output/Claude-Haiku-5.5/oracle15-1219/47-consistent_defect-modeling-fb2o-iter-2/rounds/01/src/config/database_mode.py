"""Database mode selection. SQLite is the active backend in this environment."""


class DatabaseModeManager:
    """Keeps track of the active database mode."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is unavailable here, so SQLite is always used."""
        # prefer_sqlite is accepted for interface compatibility; SQLite is the only active backend.
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite."""
        self.mode = self.SQLITE
        return True

    def get_mode(self):
        """Return the name of the active database mode."""
        return self.mode


db_mode_manager = DatabaseModeManager()
