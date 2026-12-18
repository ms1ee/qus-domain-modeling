"""Database mode selection. SQLite is the active backend in this build."""
from config.settings import FILE_PATHS

SQLITE_MODE = "sqlite"
MYSQL_MODE = "mysql"


class DatabaseModeManager:
    """Keeps track of the active database backend."""

    def __init__(self):
        self.mode = None
        self.last_message = ""

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. MySQL is not available here, so SQLite is used."""
        self.mode = SQLITE_MODE
        if prefer_sqlite:
            self.last_message = "SQLite selected as the database mode."
        else:
            self.last_message = "MySQL is not available in this environment; falling back to SQLite."
        return self.mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file and verify the connection."""
        from utils.database import db_manager  # lazy import avoids circular import

        self.mode = SQLITE_MODE
        db_manager.db_path = FILE_PATHS["db_file"]
        db_manager.close_all()
        try:
            db_manager.create_tables()
        except Exception:  # the error is logged by the database layer
            pass
        self.last_message = "Switched to SQLite."
        return db_manager.test_connection()


db_mode_manager = DatabaseModeManager()
