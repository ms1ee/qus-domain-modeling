"""Database mode selection. SQLite is the active backend in this build."""


class DatabaseModeManager:
    """Keeps track of which database backend is in use."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.current_mode = "sqlite"
        self.last_message = ""

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Choose the database mode and return its name.

        MySQL is not available in this build (no server or driver), so every
        request falls back to SQLite and a message explains the fallback.
        """
        if prefer_sqlite:
            self.current_mode = "sqlite"
            self.last_message = "Using SQLite database."
        else:
            self.current_mode = "sqlite"
            self.last_message = "MySQL is not available in this build; falling back to SQLite."
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active backend to SQLite."""
        self.current_mode = "sqlite"
        self.last_message = "Switched to SQLite database."
        return True


db_mode_manager = DatabaseModeManager()
