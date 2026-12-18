"""Database mode selection. SQLite is the active backend in this build."""


class DatabaseModeManager:
    """Chooses which database backend is used."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self) -> None:
        self.current_mode = self.SQLITE
        self.last_message = ""

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. MySQL is not available here, so SQLite is used."""
        if prefer_sqlite:
            self.current_mode = self.SQLITE
            self.last_message = "Using SQLite database."
        else:
            self.current_mode = self.SQLITE
            self.last_message = "MySQL server is not available; falling back to SQLite."
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active mode to SQLite."""
        self.current_mode = self.SQLITE
        self.last_message = "Switched to SQLite database."
        return True


db_mode_manager = DatabaseModeManager()
