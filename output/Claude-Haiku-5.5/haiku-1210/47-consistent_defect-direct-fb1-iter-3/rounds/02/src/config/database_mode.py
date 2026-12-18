"""Database mode selection. SQLite is the default and currently only supported mode."""


class DatabaseModeManager:
    """Keeps track of which database backend the system uses."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available here, so SQLite is used."""
        # prefer_sqlite is accepted for interface compatibility; SQLite is always used.
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite."""
        self.current_mode = self.SQLITE
        return self.current_mode


db_mode_manager = DatabaseModeManager()
