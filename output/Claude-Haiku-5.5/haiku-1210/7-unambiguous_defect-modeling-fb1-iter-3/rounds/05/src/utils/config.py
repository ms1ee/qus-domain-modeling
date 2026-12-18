"""System configuration management (board style, player limit, storage paths)."""
import json
import os

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROJECT_DIR = os.path.dirname(_SRC_DIR)
DATA_DIR = os.path.join(_PROJECT_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")

VALID_BOARD_STYLES = ("compact", "standard", "expanded")
MIN_MAX_PLAYERS = 2
MAX_MAX_PLAYERS = 100

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "max_players": 20,
    "db_path": DEFAULT_DB_PATH,
}


class ConfigManager:
    """Holds system settings and persists them to a JSON file."""

    def __init__(self):
        self.config_path = DEFAULT_CONFIG_PATH
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk; invalid values fall back to defaults."""
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_style")
        if style in VALID_BOARD_STYLES:
            self._settings["board_style"] = style
        max_players = data.get("max_players")
        if (isinstance(max_players, int) and not isinstance(max_players, bool)
                and MIN_MAX_PLAYERS <= max_players <= MAX_MAX_PLAYERS):
            self._settings["max_players"] = max_players
        db_path = data.get("db_path")
        if isinstance(db_path, str) and db_path.strip():
            self._settings["db_path"] = db_path

    def save(self):
        """Persist the current settings. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    @property
    def board_style(self):
        return self._settings["board_style"]

    @property
    def max_players(self):
        return self._settings["max_players"]

    @property
    def db_path(self):
        return self._settings["db_path"]

    def set_board_style(self, style):
        if style not in VALID_BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def set_max_players(self, count):
        if not isinstance(count, int) or isinstance(count, bool):
            return False
        if not MIN_MAX_PLAYERS <= count <= MAX_MAX_PLAYERS:
            return False
        self._settings["max_players"] = count
        return True

    def reset_to_defaults(self):
        """Restore default settings and persist them."""
        self._settings = dict(DEFAULT_SETTINGS)
        return self.save()
