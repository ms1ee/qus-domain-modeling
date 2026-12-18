"""Database mode selection. SQLite is the supported backend in this build."""

from config.settings import FILE_PATHS


class DatabaseModeManager:
    """Keeps track of the active database backend."""

    SQLITE = "sqlite"

    def __init__(self) -> None:
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. Only SQLite is available, so it is always chosen."""
        if not prefer_sqlite:
            print("MySQL backend is not available in this environment. Using SQLite instead.")
        self.current_mode = self.SQLITE
        return self.current_mode

    def switch_to_sqlite(self) -> bool:
        """Point the database layer at the default SQLite file."""
        from utils.database import db_manager

        db_manager.set_db_path(FILE_PATHS["db_path"])
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
