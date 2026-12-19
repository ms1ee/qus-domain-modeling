"""System configuration management (board display style, profile limits, reset)."""

import json
import os

DEFAULT_CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".board_game_system")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_CONFIG_DIR, "config.json")

VALID_DISPLAY_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "max_player_profiles": 10,
    "board_display_style": "standard",
}


class ConfigManager:
    """Holds system settings and persists them to a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk. Missing or broken files fall back to defaults."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_display_style")
        if style in VALID_DISPLAY_STYLES:
            self.settings["board_display_style"] = style
        profiles = data.get("max_player_profiles")
        if isinstance(profiles, int) and profiles > 0:
            self.settings["max_player_profiles"] = profiles
        return True

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(self.config_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_display_style(self):
        return self.settings["board_display_style"]

    def set_display_style(self, style):
        """Switch board display style. Returns False for an unknown style."""
        if style not in VALID_DISPLAY_STYLES:
            return False
        self.settings["board_display_style"] = style
        self.save()
        return True

    def get_max_player_profiles(self):
        return self.settings["max_player_profiles"]

    def reset_to_default(self):
        """Restore default settings and persist them."""
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
