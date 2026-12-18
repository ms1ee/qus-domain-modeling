"""Database mode selection.

The program uses SQLite (Python ``sqlite3``) by default. MySQL is not
available in this environment, so SQLite is always the active mode.
"""


class DatabaseModeManager:
    """Keeps track of which database backend is active."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode and return its name.

        When ``prefer_sqlite`` is False the request is noted, but SQLite is
        still used because no other backend is configured.
        """
        if not prefer_sqlite:
            print("Note: no alternative database backend is configured; using SQLite.")
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active mode to SQLite."""
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
