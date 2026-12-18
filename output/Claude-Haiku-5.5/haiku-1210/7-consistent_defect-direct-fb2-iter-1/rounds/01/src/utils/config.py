"""System configuration persistence."""

import json
import os

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ROOT_DIR = os.path.dirname(_SRC_DIR)
SAVE_DIR = os.path.join(_ROOT_DIR, "saves")
CONFIG_PATH = os.path.join(SAVE_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(SAVE_DIR, "battles.db")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=CONFIG_PATH):
        self.config_path = config_path
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self._settings, f, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        return self.save()

    def get_board_style(self):
        return self._settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        return self.set("board_style", style)

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        return self.save()
