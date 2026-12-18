"""Configuration management for the board game system."""

import copy
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_FILE = os.path.join(DATA_DIR, "battle_records.db")

BOARD_STYLES = ("compact", "standard", "expanded")
MAX_PLAYERS = 50
MAX_NAME_LENGTH = 12

DEFAULT_CONFIG = {
    "board_style": "standard",
}


class ConfigManager:
    """Loads, stores and persists system settings as a JSON file."""

    def __init__(self):
        self.config_path = CONFIG_FILE
        self.db_path = DEFAULT_DB_FILE
        self._data = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self):
        """Load settings from disk. Returns True if a file was read."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                stored = json.load(f)
        except (OSError, json.JSONDecodeError):
            return False
        if isinstance(stored, dict):
            for key in DEFAULT_CONFIG:
                if key in stored:
                    self._data[key] = stored[key]
        if self._data.get("board_style") not in BOARD_STYLES:
            self._data["board_style"] = DEFAULT_CONFIG["board_style"]
        return True

    def save(self):
        """Persist current settings to disk."""
        os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value

    def get_board_style(self):
        return self._data.get("board_style", DEFAULT_CONFIG["board_style"])

    def set_board_style(self, style):
        """Set board style ('compact', 'standard', 'expanded'). Returns success flag."""
        if style not in BOARD_STYLES:
            return False
        self._data["board_style"] = style
        self.save()
        return True

    def reset(self):
        """Restore default settings and save them."""
        self._data = copy.deepcopy(DEFAULT_CONFIG)
        self.save()
