"""Database mode selection. SQLite is the only backend available in this deployment."""

from typing import Optional


class DatabaseModeManager:
    """Tracks which database backend is in use."""

    SQLITE = "sqlite"

    def __init__(self) -> None:
        self.mode: Optional[str] = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database backend. MySQL is not available, so SQLite is used."""
        if not prefer_sqlite:
            print("Note: MySQL is not available in this environment. Falling back to SQLite.")
        self.mode = self.SQLITE
        return self.mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active backend to SQLite."""
        self.mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
