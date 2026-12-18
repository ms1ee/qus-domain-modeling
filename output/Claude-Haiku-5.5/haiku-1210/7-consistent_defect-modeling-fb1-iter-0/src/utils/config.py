"""System configuration management (display style, profile limits)."""
import json
import os

DATA_DIR = os.path.join(os.getcwd(), "data_store")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "display_style": "standard",
    "max_player_profiles": 10,
}


class ConfigManager:
    """Holds system settings in memory.

    Settings are only read from / written to a JSON file when a config_path is
    given explicitly (the application entry point does this), so that a bare
    ConfigManager() always starts from the documented defaults.
    """

    def __init__(self, config_path=None):
        self.config_path = config_path
        self._settings = dict(DEFAULT_SETTINGS)
        if self.config_path is not None:
            self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("display_style") not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_SETTINGS["display_style"]

    def _save(self):
        if self.config_path is None:
            return
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        self._save()

    def get_display_style(self):
        return self._settings.get("display_style", "standard")

    def set_display_style(self, style):
        style = str(style).strip().lower()
        if style not in DISPLAY_STYLES:
            return False
        self.set("display_style", style)
        return True

    @property
    def max_player_profiles(self):
        return int(self._settings.get("max_player_profiles", 10))

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self._save()
