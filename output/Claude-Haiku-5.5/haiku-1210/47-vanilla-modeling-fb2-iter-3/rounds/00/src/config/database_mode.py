"""Database mode selection. SQLite is the active backend in this environment."""
from config.settings import DB_FILE
from utils.database import db_manager
from utils.logger import log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self) -> None:
        self.current_mode: str | None = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        if prefer_sqlite:
            return self.switch_to_sqlite()
        print("MySQL server is not available in this environment; falling back to SQLite.")
        log_system_event("DB_MODE", "MySQL unavailable, using SQLite")
        return self.switch_to_sqlite()

    def switch_to_sqlite(self) -> str:
        db_manager.db_path = DB_FILE
        self.current_mode = self.SQLITE
        return self.SQLITE


db_mode_manager = DatabaseModeManager()
