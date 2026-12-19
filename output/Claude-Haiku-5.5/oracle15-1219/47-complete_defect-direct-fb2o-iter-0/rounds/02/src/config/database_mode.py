"""Database mode selection. SQLite is the default backend in this environment."""
from config.settings import DB_PATH
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Choose the database backend. Returns the name of the active mode."""
        if not prefer_sqlite:
            print("MySQL server is not available in this environment. Falling back to SQLite.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file. Returns True if the connection works."""
        db_manager.set_db_path(DB_PATH)
        connected = db_manager.test_connection()
        self.mode = self.SQLITE
        if connected:
            db_manager.create_tables()
            log_system_event("DB_MODE", f"SQLite active at {db_manager.db_path}")
        else:
            log_error("DB_MODE", f"Cannot connect to SQLite at {db_manager.db_path}")
            print("Warning: cannot connect to the SQLite database. Check the file path and permissions.")
        return connected


db_mode_manager = DatabaseModeManager()
