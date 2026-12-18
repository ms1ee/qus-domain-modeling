"""Database mode selection. MySQL is not available in this deployment, so SQLite is used."""
from config.settings import DATABASE_CONFIG


class DatabaseModeManager:
    SUPPORTED_MODES = ("sqlite",)

    def __init__(self):
        self.current_mode = DATABASE_CONFIG["mode"]

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. SQLite is always selected because no MySQL server is available."""
        # The prefer_sqlite argument is accepted for interface compatibility.
        self.current_mode = "sqlite"
        return self.current_mode

    def switch_to_sqlite(self):
        self.current_mode = "sqlite"
        return True

    def get_mode(self):
        return self.current_mode


db_mode_manager = DatabaseModeManager()
db_mode_manager.select_database_mode(prefer_sqlite=True)
