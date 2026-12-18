"""System configuration persistence (player profile limit, display style)."""
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "system_config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_MAX_PLAYER_PROFILES = 20
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Stores SystemConfig values (maxPlayerProfiles, defaultDisplayStyle) as JSON."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._values = self._defaults()
        self.load()

    @staticmethod
    def _defaults():
        return {
            "maxPlayerProfiles": DEFAULT_MAX_PLAYER_PROFILES,
            "defaultDisplayStyle": DEFAULT_DISPLAY_STYLE,
        }

    def load(self):
        """Load configuration from disk; invalid or missing content falls back to defaults."""
        values = self._defaults()
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
        except (OSError, ValueError):
            stored = {}
        if isinstance(stored, dict):
            max_profiles = stored.get("maxPlayerProfiles")
            if isinstance(max_profiles, int) and not isinstance(max_profiles, bool) and max_profiles > 0:
                values["maxPlayerProfiles"] = max_profiles
            style = stored.get("defaultDisplayStyle")
            if style in DISPLAY_STYLES:
                values["defaultDisplayStyle"] = style
        self._values = values
        return dict(values)

    def save(self):
        """Persist configuration to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._values, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_max_player_profiles(self):
        return self._values["maxPlayerProfiles"]

    def get_display_style(self):
        return self._values["defaultDisplayStyle"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._values["defaultDisplayStyle"] = style
        return self.save()

    def reset_to_defaults(self):
        self._values = self._defaults()
        return self.save()
