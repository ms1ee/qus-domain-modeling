"""System configuration management (board display style, storage path)."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "game_records.db")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
BOARD_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}


class ConfigManager:
    """Holds system settings and persists them as a JSON file."""

    def __init__(self):
        self.config_file = CONFIG_FILE
        self._settings = self._defaults()
        self.load()

    @staticmethod
    def _defaults():
        return {"board_style": DEFAULT_BOARD_STYLE, "db_path": DEFAULT_DB_PATH}

    def get_board_style(self):
        """Return the current board display style name."""
        return self._settings["board_style"]

    def set_board_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def get_db_path(self):
        """Return the SQLite database file path."""
        return self._settings["db_path"]

    def reset_to_default(self):
        """Restore all settings to their default values."""
        self._settings = self._defaults()

    def load(self):
        """Load settings from the JSON file. Returns True when loaded."""
        if not os.path.exists(self.config_file):
            return False
        try:
            with open(self.config_file, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self._settings["board_style"] = style
        db_path = data.get("db_path")
        if isinstance(db_path, str) and db_path:
            self._settings["db_path"] = db_path
        return True

    def save(self):
        """Persist settings to the JSON file. Returns True on success."""
        try:
            os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
            with open(self.config_file, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True
