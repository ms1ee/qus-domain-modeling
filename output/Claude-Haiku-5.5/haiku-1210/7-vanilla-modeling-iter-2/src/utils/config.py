"""System configuration management (display style, profile limits)."""
import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
MAX_PLAYER_PROFILES = 10
DEFAULT_CONFIG = {
    "display_style": "standard",
    "max_player_profiles": MAX_PLAYER_PROFILES,
}
DEFAULT_CONFIG_PATH = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "config.json"))


class ConfigManager:
    """Stores system settings and persists them as a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("display_style") not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_CONFIG["display_style"]
        return True

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self._settings, fh, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    @property
    def display_style(self):
        return self._settings.get("display_style", DEFAULT_CONFIG["display_style"])

    @display_style.setter
    def display_style(self, value):
        if value not in DISPLAY_STYLES:
            raise ValueError("unsupported display style: %s" % value)
        self._settings["display_style"] = value
        self.save()

    @property
    def max_player_profiles(self):
        return int(self._settings.get("max_player_profiles", MAX_PLAYER_PROFILES))

    def reset(self):
        self._settings = dict(DEFAULT_CONFIG)
        self.save()
