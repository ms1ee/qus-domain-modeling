"""Database mode selection. SQLite is the default and only bundled mode."""


class DatabaseModeManager:
    """Keeps track of the active database mode."""

    SUPPORTED_MODES = ("sqlite", "mysql")

    def __init__(self):
        self.current_mode = "sqlite"
        self.mysql_available = False

    def select_database_mode(self, prefer_sqlite=True):
        """Select the database mode. Returns the mode name ('sqlite' or 'mysql')."""
        if prefer_sqlite:
            self.current_mode = "sqlite"
            return self.current_mode
        # No MySQL driver is bundled with this program, so fall back to SQLite.
        self.mysql_available = False
        self.current_mode = "sqlite"
        return self.current_mode

    def switch_to_sqlite(self):
        """Switch the active mode to SQLite. Returns True on success."""
        self.current_mode = "sqlite"
        return True


db_mode_manager = DatabaseModeManager()
