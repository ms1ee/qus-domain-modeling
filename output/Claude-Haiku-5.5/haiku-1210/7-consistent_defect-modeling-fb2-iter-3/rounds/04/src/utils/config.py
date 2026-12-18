"""Persistent system configuration (board style, player roster size, exit state)."""

import json
import os

DEFAULT_CONFIG_PATH = "board_game_config.json"
VALID_BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_CONFIG = {
    "board_style": "standard",
    "max_player_profiles": 10,
    "last_exit_time": None,
}


class ConfigManager:
    """Loads and saves system settings as a JSON file."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self._data = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                stored = json.load(fh)
        except (OSError, ValueError):
            return
        if isinstance(stored, dict):
            for key in DEFAULT_CONFIG:
                if key in stored:
                    self._data[key] = stored[key]
        if self._data.get("board_style") not in VALID_BOARD_STYLES:
            self._data["board_style"] = DEFAULT_CONFIG["board_style"]

    def save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        if key == "board_style" and value not in VALID_BOARD_STYLES:
            raise ValueError("board style must be one of: " + ", ".join(VALID_BOARD_STYLES))
        self._data[key] = value
        self.save()

    def reset(self):
        self._data = dict(DEFAULT_CONFIG)
        self.save()

    @property
    def board_style(self):
        return self._data.get("board_style", DEFAULT_CONFIG["board_style"])

    @property
    def max_player_profiles(self):
        return int(self._data.get("max_player_profiles", DEFAULT_CONFIG["max_player_profiles"]))
