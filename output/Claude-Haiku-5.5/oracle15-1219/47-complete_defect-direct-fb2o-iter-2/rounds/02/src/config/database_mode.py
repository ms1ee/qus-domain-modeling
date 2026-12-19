"""Database mode selection. SQLite is the default (and only available) backend."""
from config.settings import DB_FILE
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return the active mode name."""
        if not prefer_sqlite:
            print("MySQL is not available in this environment. Falling back to SQLite.")
            log_system_event("database_mode", "MySQL unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file and make sure the schema exists."""
        from utils.database import db_manager, init_database
        db_manager.configure(DB_FILE)
        ok = init_database()
        self.current_mode = self.SQLITE
        log_system_event("database_mode", f"active mode sqlite ({db_manager.db_path})")
        return ok


db_mode_manager = DatabaseModeManager()
