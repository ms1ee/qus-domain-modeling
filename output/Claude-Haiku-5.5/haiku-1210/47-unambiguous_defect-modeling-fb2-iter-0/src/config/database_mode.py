"""Database mode selection. This build uses SQLite as the database engine."""


class DatabaseModeManager:
    """Keeps track of the active database mode."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. SQLite is the only available engine."""
        self.mode = self.SQLITE
        return self.mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active mode to SQLite."""
        self.mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
