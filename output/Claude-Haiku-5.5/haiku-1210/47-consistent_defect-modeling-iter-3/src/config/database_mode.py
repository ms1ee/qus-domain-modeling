"""Database mode selection. SQLite is the only engine available in this build."""
from config.database import DATABASE_CONFIG


class DatabaseModeManager:
    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.mode = DATABASE_CONFIG.get("engine", "sqlite")

    def select_database_mode(self, prefer_sqlite=True) -> str:
        """Select the database mode and return its name."""
        if prefer_sqlite:
            self.switch_to_sqlite()
            return self.mode
        print("MySQL is not available in this environment. Falling back to SQLite.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self) -> bool:
        DATABASE_CONFIG["engine"] = "sqlite"
        self.mode = "sqlite"
        return True


db_mode_manager = DatabaseModeManager()
