"""Database mode selection. SQLite is the active mode in this build."""


class DatabaseModeManager:
    MODE_SQLITE = "sqlite"
    MODE_MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if prefer_sqlite:
            return self.switch_to_sqlite()
        print("MySQL server is not available in this environment. Falling back to SQLite.")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite and return its name."""
        self.current_mode = self.MODE_SQLITE
        return self.current_mode


db_mode_manager = DatabaseModeManager()
