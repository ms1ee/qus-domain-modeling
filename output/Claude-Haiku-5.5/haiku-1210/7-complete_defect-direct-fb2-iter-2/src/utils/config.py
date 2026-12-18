"""System configuration management."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Holds runtime settings such as the board display style."""

    def __init__(self):
        self._settings = dict(DEFAULT_SETTINGS)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value

    def get_board_style(self):
        return self._settings.get("board_style", "standard")

    def set_board_style(self, style):
        """Switch board display style. Returns False for unknown styles."""
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def reset_to_default(self):
        self._settings = dict(DEFAULT_SETTINGS)

    def to_dict(self):
        return dict(self._settings)

    def load(self, path):
        """Load settings from a JSON file. Returns True on success."""
        if not os.path.isfile(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict):
            return False
        self._settings.update(data)
        if self.get_board_style() not in BOARD_STYLES:
            self._settings["board_style"] = "standard"
        return True

    def save(self, path):
        """Persist settings to a JSON file. Returns True on success."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False
