"""Persistent system configuration (board style, database location, session state)."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "db_path": DEFAULT_DB_PATH,
    "last_exit_time": None,
}


class ConfigManager:
    """Loads and saves system settings as a JSON file.

    Missing or corrupt configuration files fall back to defaults.
    """

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk. Returns True when a file was read successfully."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self.settings, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        return self.save()

    def get_board_style(self):
        return self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        """Switch board display style. Returns False for unknown styles."""
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        self.save()
        return True

    def get_db_path(self):
        return self.settings.get("db_path", DEFAULT_DB_PATH)

    def record_exit_time(self, timestamp):
        self.settings["last_exit_time"] = timestamp
        return self.save()

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
        return self.save()
