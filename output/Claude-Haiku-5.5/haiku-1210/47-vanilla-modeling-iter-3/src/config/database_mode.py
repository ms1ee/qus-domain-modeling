"""Database mode selection. SQLite is the supported backend in this environment."""
from config.settings import FILE_PATHS
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    """Chooses and activates the database backend."""

    def __init__(self):
        self._mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and initialise it. Returns the mode name."""
        if not prefer_sqlite:
            # No MySQL driver/server is available; fall back to SQLite.
            print("MySQL is not available in this environment; using SQLite instead.")
            log_system_event("DB_MODE", "MySQL requested but unavailable; using SQLite")
        self.switch_to_sqlite()
        return self.current_mode()

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file and create the schema."""
        from utils.database import db_manager, init_database

        try:
            db_manager.db_path = FILE_PATHS["database"]
            ok = init_database(verbose=False)
        except Exception as exc:  # defensive: never crash on mode switching
            log_error("DB_MODE_SWITCH", str(exc))
            return False
        if ok:
            self._mode = "sqlite"
            log_system_event("DB_MODE", "sqlite active")
        return ok

    def current_mode(self):
        return self._mode or "sqlite (not initialised)"


db_mode_manager = DatabaseModeManager()
