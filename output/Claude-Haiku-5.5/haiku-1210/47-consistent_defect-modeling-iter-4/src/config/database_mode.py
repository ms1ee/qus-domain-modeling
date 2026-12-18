"""Database mode selection. SQLite is the only backend available in this environment."""
from config.settings import DB_SETTINGS, FILE_PATHS


class DatabaseModeManager:
    """Keeps track of the active database mode and (re)configures the database manager."""

    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.current_mode = DB_SETTINGS["mode"]
        self.notice = ""

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the name of the selected mode."""
        if not prefer_sqlite:
            self.notice = "MySQL is not available in this environment; falling back to SQLite."
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite database file."""
        from utils.database import db_manager  # imported lazily to avoid import cycles

        db_manager.configure(FILE_PATHS["database_file"])
        self.current_mode = "sqlite"
        return True


db_mode_manager = DatabaseModeManager()
