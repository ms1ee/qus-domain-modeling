"""Database mode selection. This build uses SQLite (no MySQL driver is available)."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self.supported_modes = (self.SQLITE,)

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode. Only SQLite is supported in this build."""
        if not prefer_sqlite:
            print("Note: MySQL is not available in this build; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the database layer to the SQLite file configured in settings."""
        from utils.database import db_manager

        db_manager.db_path = FILE_PATHS["db_file"]
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
