"""Database mode selection. Only the SQLite backend is available in this environment."""


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available here, so SQLite is always used."""
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self):
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
