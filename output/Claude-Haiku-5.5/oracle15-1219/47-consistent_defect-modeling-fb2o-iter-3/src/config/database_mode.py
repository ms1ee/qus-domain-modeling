"""Database mode selection. Only SQLite is available in this deployment."""


class DatabaseModeManager:
    """Tracks which database backend is in use."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. MySQL is not available, so SQLite is always used."""
        self.mode = self.SQLITE
        return self.mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active backend to SQLite."""
        self.mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
