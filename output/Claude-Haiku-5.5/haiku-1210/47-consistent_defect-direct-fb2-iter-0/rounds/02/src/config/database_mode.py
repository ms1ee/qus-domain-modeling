"""Database mode selection. Only the SQLite mode is available with the standard library."""


class DatabaseModeManager:
    """Tracks which database backend is in use."""

    SQLITE = "sqlite"

    def __init__(self) -> None:
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. MySQL drivers are not available, so SQLite is used."""
        if not prefer_sqlite:
            print("Note: MySQL driver is not available in this environment; using SQLite.")
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active mode to SQLite."""
        self.current_mode = self.SQLITE
        return True

    def get_mode(self) -> str:
        """Return the currently active mode name."""
        return self.current_mode or self.SQLITE


db_mode_manager = DatabaseModeManager()
