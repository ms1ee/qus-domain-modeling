"""Persistent system configuration (display style, profile limits)."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")


class ConfigManager:
    """Stores system settings in a small JSON file and falls back to defaults."""

    DEFAULT_VALUES = {"maxPlayerProfiles": 20, "displayStyle": "standard"}

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self._values = dict(self.DEFAULT_VALUES)
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("displayStyle")
        if style in DISPLAY_STYLES:
            self._values["displayStyle"] = style
        max_profiles = data.get("maxPlayerProfiles")
        if isinstance(max_profiles, int) and not isinstance(max_profiles, bool) and max_profiles > 0:
            self._values["maxPlayerProfiles"] = max_profiles

    def save(self):
        """Persist settings. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._values, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    @property
    def max_player_profiles(self):
        return self._values["maxPlayerProfiles"]

    @property
    def display_style(self):
        return self._values["displayStyle"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._values["displayStyle"] = style
        self.save()
        return True

    def reset_to_defaults(self):
        self._values = dict(self.DEFAULT_VALUES)
        self.save()
