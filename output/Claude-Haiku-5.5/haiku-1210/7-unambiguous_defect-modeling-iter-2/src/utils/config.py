"""System configuration management: board display style and player profile limit."""

import json
import os

DEFAULT_BOARD_STYLE = "standard"
VALID_BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_MAX_PLAYER_PROFILES = 20
MIN_PLAYER_PROFILES = 1
MAX_PLAYER_PROFILES_LIMIT = 1000


class ConfigManager:
    """Stores system settings. When a config_path is given, settings are persisted as JSON."""

    def __init__(self, config_path=None):
        self._config_path = config_path
        self._board_style = DEFAULT_BOARD_STYLE
        self._max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.load()

    def load(self):
        if not self._config_path or not os.path.exists(self._config_path):
            return
        try:
            with open(self._config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("boardDisplayStyle")
        if style in VALID_BOARD_STYLES:
            self._board_style = style
        limit = data.get("maxPlayerProfiles")
        if (isinstance(limit, int) and not isinstance(limit, bool)
                and MIN_PLAYER_PROFILES <= limit <= MAX_PLAYER_PROFILES_LIMIT):
            self._max_player_profiles = limit

    def save(self):
        if not self._config_path:
            return
        directory = os.path.dirname(os.path.abspath(self._config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self._config_path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)

    def to_dict(self):
        return {
            "boardDisplayStyle": self._board_style,
            "maxPlayerProfiles": self._max_player_profiles,
        }

    def get_board_style(self):
        return self._board_style

    def set_board_style(self, style):
        if style not in VALID_BOARD_STYLES:
            return False
        self._board_style = style
        self.save()
        return True

    def get_max_player_profiles(self):
        return self._max_player_profiles

    def set_max_player_profiles(self, limit):
        if not isinstance(limit, int) or isinstance(limit, bool):
            return False
        if not MIN_PLAYER_PROFILES <= limit <= MAX_PLAYER_PROFILES_LIMIT:
            return False
        self._max_player_profiles = limit
        self.save()
        return True

    def reset_to_defaults(self):
        self._board_style = DEFAULT_BOARD_STYLE
        self._max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.save()
