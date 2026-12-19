"""Database mode selection. SQLite is the default and currently the only backend."""


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            print("[INFO] MySQL is not available in this environment; using SQLite instead.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite."""
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
