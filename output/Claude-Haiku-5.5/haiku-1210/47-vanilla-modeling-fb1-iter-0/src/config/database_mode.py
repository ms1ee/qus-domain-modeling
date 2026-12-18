"""Database mode selection.

SQLite (Python sqlite3) is the default and only available backend in this
environment. Requests for other backends fall back to SQLite.
"""


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self) -> None:
        self.current_mode = None
        self.available_modes = [self.SQLITE]

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("Requested database server is not available; falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the database manager to the SQLite database file."""
        from config.settings import DB_FILE
        from utils.database import db_manager

        db_manager.set_db_path(DB_FILE)
        self.current_mode = self.SQLITE
        return db_manager.test_connection()

    def get_mode(self) -> str:
        return self.current_mode or self.SQLITE


db_mode_manager = DatabaseModeManager()
