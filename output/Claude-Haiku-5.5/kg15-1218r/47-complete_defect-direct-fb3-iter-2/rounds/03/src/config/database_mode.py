"""Database mode selection. SQLite is the default (and currently only) mode."""

from config.settings import FILE_PATHS


class DatabaseModeManager:
    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.current_mode = None
        self.last_message = ""

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the active mode name."""
        if not prefer_sqlite:
            self.last_message = "MySQL is not available in this environment; falling back to SQLite."
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file. Returns True on success."""
        try:
            from utils.database import db_manager
        except Exception as exc:  # pragma: no cover - defensive
            self.last_message = f"Cannot load SQLite backend: {exc}"
            return False
        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = "sqlite"
        self.last_message = f"Using SQLite database: {db_manager.db_path}"
        return True


db_mode_manager = DatabaseModeManager()
