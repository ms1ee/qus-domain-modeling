"""System configuration: board display style and player profile limit."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "system_config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"boardDisplayStyle": "standard", "maxPlayerProfiles": 10}


class ConfigManager:
    """Holds system settings and persists them to a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("boardDisplayStyle")
        if style in BOARD_STYLES:
            self._settings["boardDisplayStyle"] = style

    def _save(self):
        try:
            folder = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(folder, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    @property
    def board_display_style(self):
        return self._settings["boardDisplayStyle"]

    @property
    def max_player_profiles(self):
        return self._settings["maxPlayerProfiles"]

    def get_board_style(self):
        return self._settings["boardDisplayStyle"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._settings["boardDisplayStyle"] = style
        self._save()
        return True

    def get_max_player_profiles(self):
        return self._settings["maxPlayerProfiles"]

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self._save()

    def to_dict(self):
        return dict(self._settings)
