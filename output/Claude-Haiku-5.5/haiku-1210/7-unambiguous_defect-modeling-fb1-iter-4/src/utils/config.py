"""System configuration management (display style and profile limits)."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 20
DEFAULT_CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".boardgame_config.json")


class ConfigManager:
    """Holds system preferences and persists them as a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style
        max_profiles = data.get("max_player_profiles")
        if isinstance(max_profiles, int) and not isinstance(max_profiles, bool) and max_profiles > 0:
            self.max_player_profiles = max_profiles

    def save(self):
        payload = {
            "display_style": self.display_style,
            "max_player_profiles": self.max_player_profiles,
        }
        try:
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.save()
