"""Database mode selection. SQLite is the only mode available in this environment."""
from config.settings import DB_FILE
from utils.logger import log_error, log_system_event


class DatabaseModeManager:
    SQLITE = "sqlite"
    MYSQL = "mysql"

    def __init__(self) -> None:
        self.mode = None

    def select_database_mode(self, prefer_sqlite: bool = True) -> str:
        """Select the database mode. MySQL is not available, so SQLite is used."""
        if not prefer_sqlite:
            print("Note: MySQL is not available in this environment; using SQLite instead.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self) -> bool:
        """Point the database manager at the SQLite file under data/."""
        try:
            from utils.database import db_manager
            db_manager.db_path = DB_FILE
            self.mode = self.SQLITE
            log_system_event("database mode", f"sqlite file={DB_FILE}")
            return True
        except Exception as exc:  # never crash on mode switching
            log_error("switch database mode", str(exc))
            return False


db_mode_manager = DatabaseModeManager()
