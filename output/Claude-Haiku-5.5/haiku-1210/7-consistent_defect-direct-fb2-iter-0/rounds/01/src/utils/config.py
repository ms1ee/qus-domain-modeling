"""Persistent system configuration (board style, active battle state)."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "config.json")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"


class ConfigManager:
    """Stores user settings and the id of the battle currently in progress."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = self._default_data()
        self.load()

    @staticmethod
    def _default_data():
        return {"board_style": DEFAULT_BOARD_STYLE, "active_game_id": None}

    def load(self):
        """Load settings from disk. Returns False if the file is missing or invalid."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(raw, dict):
            return False
        style = raw.get("board_style")
        if style in BOARD_STYLES:
            self._data["board_style"] = style
        game_id = raw.get("active_game_id")
        if isinstance(game_id, int):
            self._data["active_game_id"] = game_id
        return True

    def save(self):
        """Write settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_board_style(self):
        return self._data["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._data["board_style"] = style
        self.save()
        return True

    def get_active_game_id(self):
        return self._data["active_game_id"]

    def set_active_game_id(self, game_id):
        self._data["active_game_id"] = game_id
        self.save()

    def reset(self):
        """Restore default settings."""
        self._data = self._default_data()
        self.save()
