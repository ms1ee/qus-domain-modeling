"""Database mode selection. SQLite is the supported database mode in this environment."""
from config.settings import DB_FILE
from utils.database import db_manager, init_database


class DatabaseModeManager:
    """Chooses and switches the active database backend."""

    MODE_SQLITE = "sqlite"

    def __init__(self):
        self.current_mode = None

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the name of the active mode."""
        if not prefer_sqlite:
            print("Note: MySQL server support is not available in this environment; using SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database layer at the SQLite file and make sure the schema exists."""
        db_manager.db_path = DB_FILE
        self.current_mode = self.MODE_SQLITE
        init_database()
        return db_manager.test_connection()


db_mode_manager = DatabaseModeManager()
