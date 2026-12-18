"""Database mode selection. SQLite is the only available backend."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Selects and switches the database backend."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Return the active database mode. MySQL is not available, so SQLite is used."""
        # prefer_sqlite is accepted for interface compatibility; SQLite is always used.
        self.mode = self.SQLITE
        return self.mode

    def switch_to_sqlite(self) -> bool:
        """Point the database layer at the default SQLite file."""
        from utils.database import db_manager  # lazy import avoids import cycles

        try:
            db_manager.db_path = FILE_PATHS["db_path"]
            self.mode = self.SQLITE
            return True
        except Exception:
            return False


db_mode_manager = DatabaseModeManager()
