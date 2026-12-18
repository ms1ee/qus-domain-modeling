"""Database mode selection and switching."""
from config.database import SQLITE_DB_PATH, MYSQL_CONFIG


class DatabaseModeManager:
    """Chooses the database backend used by utils.database."""

    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = None
        self.mysql_config = dict(MYSQL_CONFIG)

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        MySQL needs a third-party driver that is not available, so any
        request for MySQL falls back to SQLite with a logged notice.
        """
        if not prefer_sqlite:
            from utils.logger import log_system_event
            log_system_event("DB_MODE", "MySQL driver unavailable; falling back to SQLite.")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Point the database manager at the SQLite file. Returns True."""
        from utils.database import db_manager
        db_manager.db_path = SQLITE_DB_PATH
        self.current_mode = self.SQLITE
        return True


db_mode_manager = DatabaseModeManager()
