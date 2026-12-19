"""Database mode selection. SQLite is the default and currently only supported mode."""
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self):
        self.current_mode = self.SQLITE

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name in use."""
        if prefer_sqlite:
            self.switch_to_sqlite()
            return self.current_mode
        log_system_event("database_mode",
                         "MySQL is not available in this build; falling back to SQLite")
        self.switch_to_sqlite()
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite."""
        self.current_mode = self.SQLITE
        log_system_event("database_mode", "active mode set to sqlite")
        return True


db_mode_manager = DatabaseModeManager()
