"""Database mode selection. Only the SQLite mode is available in this build."""
from config.settings import FILE_PATHS, ensure_directories


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None
        self.available_modes = [self.SQLITE]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        MySQL is not available in this environment, so SQLite is always used.
        """
        if not prefer_sqlite:
            print("Notice: MySQL is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file in the data directory."""
        from utils.database import db_manager  # local import avoids circular imports

        ensure_directories()
        db_manager.set_db_path(FILE_PATHS["db_file"])
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
