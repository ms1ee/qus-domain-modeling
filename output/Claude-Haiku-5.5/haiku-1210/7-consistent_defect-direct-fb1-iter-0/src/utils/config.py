"""System configuration management."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_records.db")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "board_style": "standard",
}


class ConfigManager:
    """Loads, stores and updates system settings persisted as JSON."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk. Returns True when a file was read."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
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
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value

    def get_board_style(self):
        style = self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])
        return style if style in BOARD_STYLES else DEFAULT_SETTINGS["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        return True

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
