"""Database mode selection. SQLite is the default (and only available) backend."""


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database backend and return its name.

        MySQL drivers are not available in this environment, so SQLite is used.
        """
        if not prefer_sqlite:
            print("Notice: MySQL is not available in this environment. Using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch to SQLite mode. Returns True when the database is reachable."""
        from utils.database import db_manager

        connected = db_manager.test_connection()
        self.current_mode = self.SQLITE
        return connected


db_mode_manager = DatabaseModeManager()
