"""Database mode selection. SQLite is the supported backend in this build."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Selects and switches the active database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the selected mode name."""
        if not prefer_sqlite:
            print("MySQL support is not available in this build; using SQLite instead.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file. Returns True on success."""
        from utils.database import db_manager
        try:
            db_manager.reconfigure(FILE_PATHS["db_file"])
            self.current_mode = self.SQLITE
            return True
        except OSError as exc:
            print(f"Failed to switch to SQLite: {exc}")
            return False


db_mode_manager = DatabaseModeManager()
