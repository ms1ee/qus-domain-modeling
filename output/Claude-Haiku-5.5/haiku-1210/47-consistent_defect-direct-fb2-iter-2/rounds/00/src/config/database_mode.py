"""Database mode selection. SQLite is the default (and currently only) backend."""
from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Chooses the database backend and prepares it for use."""

    SQLITE = "sqlite"

    def __init__(self):
        self.mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database backend and return its name.

        MySQL is not available in this environment, so SQLite is used
        regardless of the preference.
        """
        if not prefer_sqlite:
            print("[Info] MySQL is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file and ensure the schema exists."""
        from utils.database import db_manager, DatabaseError  # local import avoids cycles

        db_manager.db_path = FILE_PATHS["sqlite_db"]
        try:
            db_manager.create_tables()
        except DatabaseError as exc:
            print(f"[Error] Could not prepare SQLite database: {exc}")
            return False
        self.mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
