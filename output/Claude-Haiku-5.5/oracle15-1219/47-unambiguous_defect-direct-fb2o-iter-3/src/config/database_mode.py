"""Database mode selection. Only the SQLite backend is available in this build."""
from config.settings import DB_FILE


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None
        self.db_path = DB_FILE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend and return its name."""
        if prefer_sqlite:
            return self.switch_to_sqlite()
        print("MySQL is not available in this environment. Falling back to SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Switch the active backend to SQLite."""
        self.mode = self.SQLITE
        self.db_path = DB_FILE
        return self.mode


db_mode_manager = DatabaseModeManager()
