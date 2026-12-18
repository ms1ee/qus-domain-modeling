"""System configuration: board display style, limits and cache behaviour."""

import json
import os

VALID_BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "max_profiles": 10,
    "cache_interval": 5,
}


class ConfigManager:
    """Holds system settings in memory and optionally persists them as JSON."""

    def __init__(self, config_path=None):
        self.config_path = config_path
        self._settings = dict(DEFAULT_SETTINGS)
        if config_path and os.path.exists(config_path):
            self.load()

    # ----- accessors -----
    def get(self, key, default=None):
        return self._settings.get(key, default)

    @property
    def board_style(self):
        return self._settings["board_style"]

    @property
    def max_profiles(self):
        return int(self._settings["max_profiles"])

    @property
    def cache_interval(self):
        return max(1, int(self._settings["cache_interval"]))

    # ----- mutators -----
    def set(self, key, value):
        if key == "board_style" and value not in VALID_BOARD_STYLES:
            return False
        self._settings[key] = value
        self.save()
        return True

    def set_board_style(self, style):
        style = str(style).strip().lower()
        if style not in VALID_BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        self.save()
        return True

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()

    # ----- persistence -----
    def load(self):
        if not self.config_path:
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        for key, default in DEFAULT_SETTINGS.items():
            self._settings[key] = data.get(key, default)
        if self._settings["board_style"] not in VALID_BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self):
        if not self.config_path:
            return False
        directory = os.path.dirname(os.path.abspath(self.config_path))
        try:
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True
