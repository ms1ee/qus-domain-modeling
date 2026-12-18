"""Database mode selection. SQLite is the active backend in this environment."""
from config.settings import FILE_PATHS
from utils.database import db_manager


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available, so SQLite is always used."""
        if not prefer_sqlite:
            print("[INFO] MySQL is not available in this environment. Falling back to SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Switch the active database to the SQLite file under data/."""
        db_manager.set_db_path(FILE_PATHS["db_file"])
        self.current_mode = self.SQLITE
        return self.SQLITE


db_mode_manager = DatabaseModeManager()
