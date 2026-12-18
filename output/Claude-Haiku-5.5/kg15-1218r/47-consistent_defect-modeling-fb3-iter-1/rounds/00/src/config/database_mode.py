"""Database mode selection. SQLite is the active mode in this build."""
import importlib.util

SQLITE = "sqlite"
MYSQL = "mysql"


class DatabaseModeManager:
    """Keeps track of which database backend is in use."""

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. SQLite is always available; MySQL is used only if a driver exists."""
        if prefer_sqlite:
            self.current_mode = SQLITE
            return self.current_mode
        mysql_driver = importlib.util.find_spec("mysql.connector") is not None
        if mysql_driver:
            print("[INFO] MySQL driver detected, but this build uses SQLite as its database backend.")
        else:
            print("[INFO] MySQL is not available. Falling back to SQLite.")
        self.current_mode = SQLITE
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Switch the active mode to SQLite."""
        self.current_mode = SQLITE
        return True


db_mode_manager = DatabaseModeManager()
