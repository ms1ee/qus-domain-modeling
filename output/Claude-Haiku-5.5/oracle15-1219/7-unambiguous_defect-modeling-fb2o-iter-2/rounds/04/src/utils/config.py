"""System configuration management for the board game platform."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_RUNTIME_DIR = os.path.join(PROJECT_ROOT, "runtime_data")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_RUNTIME_DIR, "system_config.json")
DEFAULT_DB_PATH = os.path.join(DEFAULT_RUNTIME_DIR, "board_game.db")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 10
MIN_PLAYER_PROFILES = 1
MAX_PLAYER_PROFILES = 100


class ConfigManager:
    """Loads, validates, stores and resets system configuration values."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.load()

    def load(self):
        """Load configuration from disk if a valid file exists."""
        if not os.path.isfile(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style
        limit = data.get("max_player_profiles")
        if (isinstance(limit, int) and not isinstance(limit, bool)
                and MIN_PLAYER_PROFILES <= limit <= MAX_PLAYER_PROFILES):
            self.max_player_profiles = limit
        return True

    def save(self):
        """Persist configuration to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "display_style": self.display_style,
                        "max_player_profiles": self.max_player_profiles,
                    },
                    handle,
                    ensure_ascii=False,
                    indent=2,
                )
        except OSError:
            return False
        return True

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def get_max_player_profiles(self):
        return self.max_player_profiles

    def set_max_player_profiles(self, value):
        if (not isinstance(value, int) or isinstance(value, bool)
                or not MIN_PLAYER_PROFILES <= value <= MAX_PLAYER_PROFILES):
            return False
        self.max_player_profiles = value
        self.save()
        return True

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.save()
        return True
