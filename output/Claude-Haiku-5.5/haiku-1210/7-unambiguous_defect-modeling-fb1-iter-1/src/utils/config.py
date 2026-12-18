"""System configuration management (display style, profile limits)."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 20
DEFAULT_CONFIG_FILENAME = "boardgame_config.json"


class ConfigManager:
    """Holds system configuration.

    Defaults are used unless an explicit config_path is provided, in which case
    the JSON file at that path is loaded and saved. This keeps unit tests free
    from stale state in the working directory.
    """

    def __init__(self, config_path=None):
        self.config_path = config_path
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.display_style = DEFAULT_DISPLAY_STYLE
        self._load()

    def _load(self):
        if not self.config_path or not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style
        limit = data.get("max_player_profiles")
        if isinstance(limit, int) and 1 <= limit <= 100:
            self.max_player_profiles = limit

    def save(self):
        if not self.config_path:
            return
        data = {
            "display_style": self.display_style,
            "max_player_profiles": self.max_player_profiles,
        }
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        """Switch board display style; returns False for unknown styles."""
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def get_max_player_profiles(self):
        return self.max_player_profiles

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.save()
