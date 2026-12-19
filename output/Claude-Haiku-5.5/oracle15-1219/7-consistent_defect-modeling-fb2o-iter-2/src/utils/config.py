"""System configuration management (board display style, profile limits)."""

import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(BASE_DIR, "data", "system_config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Holds system settings and persists them to a JSON file on change."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.board_display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = MAX_PLAYER_PROFILES
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        style = data.get("boardDisplayStyle")
        if style in DISPLAY_STYLES:
            self.board_display_style = style

    def get_display_style(self):
        return self.board_display_style

    def set_display_style(self, style):
        normalized = (style or "").strip().lower()
        if normalized not in DISPLAY_STYLES:
            return False
        self.board_display_style = normalized
        self.save()
        return True

    def get_max_player_profiles(self):
        return self.max_player_profiles

    def reset_to_defaults(self):
        self.board_display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = MAX_PLAYER_PROFILES
        self.save()

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "boardDisplayStyle": self.board_display_style,
            "maxPlayerProfiles": self.max_player_profiles,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
