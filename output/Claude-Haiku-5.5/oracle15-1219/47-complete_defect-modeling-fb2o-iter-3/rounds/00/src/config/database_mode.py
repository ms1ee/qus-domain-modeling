"""Database mode selection. SQLite is the supported backend in this build."""
from config.settings import FILE_PATHS
from utils.logger import log_system_event


class DatabaseModeManager:
    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.mode = None
        self.last_error = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name."""
        if not prefer_sqlite:
            self.last_error = "MySQL is not available in this environment; using SQLite."
            print(f"[INFO] {self.last_error}")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file. Returns True on success."""
        try:
            from utils.database import db_manager
            db_manager.db_path = FILE_PATHS["db_file"]
            db_manager.close_all()
            self.mode = "sqlite"
            self.last_error = None
            log_system_event("database_mode", f"sqlite:{FILE_PATHS['db_file']}")
            return True
        except Exception as exc:  # defensive: never crash on mode switch
            self.last_error = str(exc)
            print(f"[ERROR] Could not switch to SQLite: {exc}")
            return False


db_mode_manager = DatabaseModeManager()
