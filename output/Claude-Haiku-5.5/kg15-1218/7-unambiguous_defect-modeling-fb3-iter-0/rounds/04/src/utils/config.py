"""System configuration management (display style, player profile limit)."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")


class ConfigManager:
    """Holds system settings. Persists to a JSON file when a path is given."""

    DEFAULTS = {
        "display_style": "standard",
        "max_player_profiles": 10,
    }
    MIN_PROFILES = 1
    MAX_PROFILES = 100

    def __init__(self, config_file=None):
        self.config_file = config_file
        self._values = dict(self.DEFAULTS)
        self.load()

    def load(self):
        """Load settings from the config file if it exists. Returns True on success."""
        if not self.config_file or not os.path.exists(self.config_file):
            return False
        try:
            with open(self.config_file, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self._values["display_style"] = style
        count = data.get("max_player_profiles")
        if isinstance(count, int) and self.MIN_PROFILES <= count <= self.MAX_PROFILES:
            self._values["max_player_profiles"] = count
        return True

    def save(self):
        """Persist settings to the config file (no-op when no file is configured)."""
        if not self.config_file:
            return
        directory = os.path.dirname(os.path.abspath(self.config_file))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_file, "w", encoding="utf-8") as handle:
            json.dump(self._values, handle, ensure_ascii=False, indent=2)

    def get_display_style(self):
        return self._values["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._values["display_style"] = style
        self.save()
        return True

    def get_max_player_profiles(self):
        return self._values["max_player_profiles"]

    def set_max_player_profiles(self, count):
        if not isinstance(count, int) or not (self.MIN_PROFILES <= count <= self.MAX_PROFILES):
            return False
        self._values["max_player_profiles"] = count
        self.save()
        return True

    def reset_to_defaults(self):
        self._values = dict(self.DEFAULTS)
        self.save()
