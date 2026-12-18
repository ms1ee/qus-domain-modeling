"""System configuration with optional JSON persistence."""

import json
import os

VALID_BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "boardDisplayStyle": "standard",
    "maxPlayerProfiles": 10,
}


class ConfigManager:
    """Holds board display style and profile limits.

    Persistence is enabled only when a config_path is supplied.
    """

    def __init__(self, config_path=None):
        self._config_path = config_path
        self._settings = dict(DEFAULT_SETTINGS)
        if config_path and os.path.exists(config_path):
            self.load()

    @property
    def config_path(self):
        return self._config_path

    @property
    def board_display_style(self):
        return self._settings["boardDisplayStyle"]

    @property
    def max_player_profiles(self):
        return self._settings["maxPlayerProfiles"]

    def set_board_display_style(self, style):
        if style not in VALID_BOARD_STYLES:
            raise ValueError(f"invalid board style: {style!r}")
        self._settings["boardDisplayStyle"] = style
        self.save()
        return True

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()
        return True

    def load(self):
        try:
            with open(self._config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("boardDisplayStyle")
        if style in VALID_BOARD_STYLES:
            self._settings["boardDisplayStyle"] = style
        profiles = data.get("maxPlayerProfiles")
        if isinstance(profiles, int) and not isinstance(profiles, bool) and profiles > 0:
            self._settings["maxPlayerProfiles"] = profiles
        return True

    def save(self):
        if not self._config_path:
            return False
        folder = os.path.dirname(os.path.abspath(self._config_path))
        os.makedirs(folder, exist_ok=True)
        with open(self._config_path, "w", encoding="utf-8") as fh:
            json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        return True
