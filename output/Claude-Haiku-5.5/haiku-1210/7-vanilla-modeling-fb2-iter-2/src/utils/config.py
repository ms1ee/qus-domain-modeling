"""System configuration: board display style and profile limits."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "system_config.json")

VALID_DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Holds runtime configuration and persists it to a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._display_style = DEFAULT_DISPLAY_STYLE
        self._max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.load()

    @property
    def board_display_style(self):
        return self._display_style

    @property
    def max_player_profiles(self):
        return self._max_player_profiles

    def get_display_style(self):
        return self._display_style

    def set_display_style(self, style):
        normalized = str(style).strip().lower()
        if normalized not in VALID_DISPLAY_STYLES:
            return False
        self._display_style = normalized
        self.save()
        return True

    def reset_to_defaults(self):
        self._display_style = DEFAULT_DISPLAY_STYLE
        self._max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.save()

    def load(self):
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = str(data.get("boardDisplayStyle", "")).lower()
        if style in VALID_DISPLAY_STYLES:
            self._display_style = style
        max_profiles = data.get("maxPlayerProfiles")
        if isinstance(max_profiles, int) and max_profiles > 0:
            self._max_player_profiles = max_profiles
        return True

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "boardDisplayStyle": self._display_style,
                        "maxPlayerProfiles": self._max_player_profiles,
                    },
                    fh,
                    ensure_ascii=False,
                    indent=2,
                )
        except OSError:
            return False
        return True
