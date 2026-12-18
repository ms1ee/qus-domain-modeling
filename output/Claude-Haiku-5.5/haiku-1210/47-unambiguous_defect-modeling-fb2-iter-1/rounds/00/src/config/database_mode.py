"""Database mode selection. SQLite is the supported backend in this build."""
from config.settings import DB_MODE


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self) -> None:
        self.mode = DB_MODE
        self.last_message = "SQLite is the default database mode."

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. Returns the mode name in use."""
        if prefer_sqlite:
            self.mode = self.SQLITE
            self.last_message = "SQLite selected (default mode)."
        else:
            self.mode = self.SQLITE
            self.last_message = "MySQL is not available in this environment; using SQLite."
        return self.mode

    def switch_to_sqlite(self) -> bool:
        """Switch to SQLite mode."""
        self.mode = self.SQLITE
        self.last_message = "Switched to SQLite."
        return True

    def describe(self) -> str:
        return f"{self.mode} ({self.last_message})"


db_mode_manager = DatabaseModeManager()
