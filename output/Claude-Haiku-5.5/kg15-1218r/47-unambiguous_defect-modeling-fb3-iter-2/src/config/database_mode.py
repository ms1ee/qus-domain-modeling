"""Database mode selection. Only SQLite is available in this environment."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is unavailable, so SQLite is always used."""
        self.current_mode = self.MODE_SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch to SQLite. A database path that is already configured is kept;
        the default file is used only when no path has been set."""
        from utils.database import db_manager
        if not db_manager.db_path:
            db_manager.db_path = FILE_PATHS["db_file"]
            db_manager.close_pool()
        self.current_mode = self.MODE_SQLITE
        return True


db_mode_manager = DatabaseModeManager()
