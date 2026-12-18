"""System configuration: board display style and player profile limits."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 10
MIN_PLAYER_PROFILES = 1
MAX_PLAYER_PROFILES_LIMIT = 100


class ConfigManager:
    """Holds system configuration and optionally persists it as JSON."""

    def __init__(self, config_path=None):
        self._config_path = config_path
        self._display_style = DEFAULT_DISPLAY_STYLE
        self._max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self._load()

    # ----- persistence -------------------------------------------------
    def _load(self):
        if not self._config_path or not os.path.isfile(self._config_path):
            return
        try:
            with open(self._config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("displayStyle")
        if style in DISPLAY_STYLES:
            self._display_style = style
        limit = data.get("maxPlayerProfiles")
        if isinstance(limit, int) and not isinstance(limit, bool):
            if MIN_PLAYER_PROFILES <= limit <= MAX_PLAYER_PROFILES_LIMIT:
                self._max_player_profiles = limit

    def _save(self):
        if not self._config_path:
            return False
        try:
            directory = os.path.dirname(os.path.abspath(self._config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self._config_path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    # ----- accessors ---------------------------------------------------
    def to_dict(self):
        return {
            "displayStyle": self._display_style,
            "maxPlayerProfiles": self._max_player_profiles,
        }

    def get_display_style(self):
        return self._display_style

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._display_style = style
        self._save()
        return True

    def get_max_player_profiles(self):
        return self._max_player_profiles

    def set_max_player_profiles(self, limit):
        if not isinstance(limit, int) or isinstance(limit, bool):
            return False
        if not (MIN_PLAYER_PROFILES <= limit <= MAX_PLAYER_PROFILES_LIMIT):
            return False
        self._max_player_profiles = limit
        self._save()
        return True

    def reset_to_defaults(self):
        self._display_style = DEFAULT_DISPLAY_STYLE
        self._max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self._save()
