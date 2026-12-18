"""Database mode selection. This build always uses SQLite."""


class DatabaseModeManager:
    MODE_SQLITE = "SQLite"
    MODE_MYSQL = "MySQL"

    def __init__(self):
        self.mode = None
        self.supported_modes = (self.MODE_SQLITE,)

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode and return its name.

        MySQL is not available in this build, so SQLite is always used.
        """
        if not prefer_sqlite:
            print("MySQL support is not available in this build; using SQLite instead.")
        self.switch_to_sqlite()
        return self.mode

    def switch_to_sqlite(self):
        """Switch the active database mode to SQLite."""
        self.mode = self.MODE_SQLITE
        return True


db_mode_manager = DatabaseModeManager()
