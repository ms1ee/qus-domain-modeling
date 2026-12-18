"""Database mode selection. This build uses SQLite as the database engine."""


class DatabaseModeManager:
    """Tracks the active database mode."""

    SQLITE = "sqlite"

    def __init__(self) -> None:
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. Only SQLite is available in this build."""
        if not prefer_sqlite:
            print("MySQL mode is not available in this build; using SQLite instead.")
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active mode to SQLite."""
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
