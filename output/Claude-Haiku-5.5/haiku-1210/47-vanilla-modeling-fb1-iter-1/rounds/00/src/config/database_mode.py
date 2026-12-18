"""Database mode selection. SQLite is the supported backend."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None
        self.available_modes = [self.SQLITE]

    def select_database_mode(self, prefer_sqlite=True) -> str:
        if not prefer_sqlite:
            print("MySQL is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self) -> bool:
        from utils.database import db_manager

        db_manager.db_path = FILE_PATHS["database"]
        self.mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
