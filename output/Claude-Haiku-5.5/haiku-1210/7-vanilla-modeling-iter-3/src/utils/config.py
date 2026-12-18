"""System configuration storage."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
MAX_PLAYERS = 10


class ConfigManager:
    """Keeps system settings in memory; load/save persist them as JSON."""

    def __init__(self, config_path=None):
        self._config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = self._default_settings()

    @staticmethod
    def _default_settings():
        return {"board_style": DEFAULT_BOARD_STYLE, "unfinished_battle_ids": []}

    @property
    def config_path(self):
        return self._config_path

    @property
    def max_players(self):
        return MAX_PLAYERS

    def get_board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def get_unfinished_battle_ids(self):
        return list(self._settings["unfinished_battle_ids"])

    def set_unfinished_battle_ids(self, ids):
        self._settings["unfinished_battle_ids"] = [int(i) for i in ids]

    def reset(self):
        self._settings = self._default_settings()

    def load(self):
        if not os.path.exists(self._config_path):
            return False
        try:
            with open(self._config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self._settings["board_style"] = style
        ids = data.get("unfinished_battle_ids")
        if isinstance(ids, list):
            self._settings["unfinished_battle_ids"] = [i for i in ids if isinstance(i, int)]
        return True

    def save(self):
        directory = os.path.dirname(os.path.abspath(self._config_path))
        try:
            os.makedirs(directory, exist_ok=True)
            with open(self._config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True
