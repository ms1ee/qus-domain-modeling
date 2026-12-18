"""Database mode selection. SQLite is the default and currently only available mode."""

from config.settings import FILE_PATHS


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.current_mode = self.MODE_SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available here, so SQLite is used as fallback."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment. Falling back to SQLite.")
        self.current_mode = self.MODE_SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        self.current_mode = self.MODE_SQLITE
        return True

    def get_db_file(self):
        return FILE_PATHS["db_file"]


db_mode_manager = DatabaseModeManager()
