"""System configuration persisted as a JSON file in the working directory."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "display_style": "standard",
    "max_player_profiles": 10,
}


class ConfigManager:
    """Holds board display style and other system settings."""

    FILE_NAME = "battle_config.json"

    def __init__(self):
        self._path = os.path.join(os.getcwd(), self.FILE_NAME)
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self._settings["display_style"] = style
        profiles = data.get("max_player_profiles")
        if isinstance(profiles, int) and profiles > 0:
            self._settings["max_player_profiles"] = profiles

    def save(self):
        try:
            with open(self._path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        return self.save()

    def get_display_style(self):
        return self._settings["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        return self.set("display_style", style)

    def get_max_player_profiles(self):
        return self._settings["max_player_profiles"]

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        return self.save()
