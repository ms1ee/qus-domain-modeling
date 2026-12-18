"""System configuration management (display style, profile limit, optional persistence)."""
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DEFAULT_DATA_DIR, "battles.db")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "max_player_profiles": 10,
    "display_style": "standard",
}


class ConfigManager:
    """Holds system settings in memory; load()/save() handle optional persistence."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)

    def load(self):
        """Load settings from the JSON file; invalid or missing data keeps defaults."""
        data = {}
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
                if isinstance(loaded, dict):
                    data = loaded
            except (OSError, ValueError):
                data = {}
        self.settings = dict(DEFAULT_SETTINGS)
        for key in DEFAULT_SETTINGS:
            if key in data:
                self.settings[key] = data[key]
        self._sanitize()

    def _sanitize(self):
        if self.settings.get("display_style") not in DISPLAY_STYLES:
            self.settings["display_style"] = DEFAULT_SETTINGS["display_style"]
        try:
            self.settings["max_player_profiles"] = int(self.settings["max_player_profiles"])
        except (TypeError, ValueError):
            self.settings["max_player_profiles"] = DEFAULT_SETTINGS["max_player_profiles"]
        if self.settings["max_player_profiles"] < 1:
            self.settings["max_player_profiles"] = DEFAULT_SETTINGS["max_player_profiles"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self.settings, fh, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value

    def get_display_style(self):
        return self.settings.get("display_style", DEFAULT_SETTINGS["display_style"])

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.settings["display_style"] = style
        return True

    def get_max_player_profiles(self):
        return int(self.settings.get("max_player_profiles", DEFAULT_SETTINGS["max_player_profiles"]))

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
