"""Database mode selection. Only the SQLite backend is available in this build."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None
        self.supported_modes = (self.SQLITE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database backend and return the selected mode name."""
        if not prefer_sqlite:
            print("[INFO] MySQL is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the shared database manager at the SQLite database file."""
        try:
            from utils.database import db_manager
            db_manager.db_path = FILE_PATHS["db_file"]
            self.mode = self.SQLITE
            return True
        except Exception as exc:  # never crash on mode selection
            from utils.logger import log_error
            log_error("switch_to_sqlite", repr(exc))
            return False


db_mode_manager = DatabaseModeManager()
