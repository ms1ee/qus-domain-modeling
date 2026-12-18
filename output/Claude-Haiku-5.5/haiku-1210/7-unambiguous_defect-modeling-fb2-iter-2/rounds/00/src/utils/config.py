"""System configuration storage (display style, player profile limit, defaults)."""

import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "boardgame_data.db")
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "boardgame_config.json")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 20
MIN_PLAYER_PROFILES = 2
MAX_PLAYER_PROFILES_LIMIT = 100


class ConfigManager:
    """Stores system configuration (SystemConfig) in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.config_id = "default"
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.load()

    def load(self):
        """Load configuration from disk. Returns True when a file was read."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        self.config_id = str(data.get("configId", self.config_id))
        style = data.get("displayStyle")
        if style in DISPLAY_STYLES:
            self.display_style = style
        limit = data.get("maxPlayerProfiles")
        if isinstance(limit, int) and not isinstance(limit, bool):
            if MIN_PLAYER_PROFILES <= limit <= MAX_PLAYER_PROFILES_LIMIT:
                self.max_player_profiles = limit
        return True

    def save(self):
        """Persist configuration to disk. Returns True on success."""
        data = {
            "configId": self.config_id,
            "displayStyle": self.display_style,
            "maxPlayerProfiles": self.max_player_profiles,
        }
        try:
            directory = os.path.dirname(self.config_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        """Switch board display style. Returns False for an unknown style."""
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        return self.save()

    def get_max_player_profiles(self):
        return self.max_player_profiles

    def set_max_player_profiles(self, value):
        if not isinstance(value, int) or isinstance(value, bool):
            return False
        if not MIN_PLAYER_PROFILES <= value <= MAX_PLAYER_PROFILES_LIMIT:
            return False
        self.max_player_profiles = value
        return self.save()

    def reset_to_defaults(self):
        """Revert all configuration values to their defaults."""
        self.config_id = "default"
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        return self.save()
