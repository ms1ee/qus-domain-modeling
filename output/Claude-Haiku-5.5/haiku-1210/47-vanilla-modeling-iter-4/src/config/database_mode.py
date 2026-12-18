"""Database mode selection. SQLite is the default (and currently only available) mode."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Selects and switches the active database backend."""

    def __init__(self):
        self.mode = None
        self.db_path = FILE_PATHS["db_file"]

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode. Returns the name of the selected mode."""
        if not prefer_sqlite:
            print("MySQL support is not available in this build. Falling back to SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self) -> str:
        """Switch the database layer to SQLite. Returns the mode name 'sqlite'."""
        from utils.database import db_manager  # local import avoids circular imports

        self.mode = "sqlite"
        self.db_path = FILE_PATHS["db_file"]
        db_manager.db_path = self.db_path
        return self.mode


db_mode_manager = DatabaseModeManager()
