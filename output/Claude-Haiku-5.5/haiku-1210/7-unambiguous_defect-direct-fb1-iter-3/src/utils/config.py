"""Persistent configuration and system state management."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
DATABASE_FILE = os.path.join(DATA_DIR, "battle.db")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"


class ConfigManager:
    """Stores the board display style and the ids of battles in progress."""

    def __init__(self):
        self._config_path = CONFIG_FILE
        self._settings = self._default_settings()
        self._load()

    @staticmethod
    def _default_settings():
        return {"board_style": DEFAULT_BOARD_STYLE, "active_game_ids": []}

    def _load(self):
        try:
            with open(self._config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self._settings["board_style"] = style
        ids = data.get("active_game_ids")
        if isinstance(ids, list):
            self._settings["active_game_ids"] = [
                int(x) for x in ids if isinstance(x, int) and not isinstance(x, bool)
            ]

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            os.makedirs(os.path.dirname(self._config_path), exist_ok=True)
            with open(self._config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        self.save()
        return True

    def get_active_game_ids(self):
        return list(self._settings["active_game_ids"])

    def add_active_game(self, game_id):
        if game_id not in self._settings["active_game_ids"]:
            self._settings["active_game_ids"].append(game_id)
        self.save()

    def remove_active_game(self, game_id):
        if game_id in self._settings["active_game_ids"]:
            self._settings["active_game_ids"].remove(game_id)
        self.save()

    def reset_to_defaults(self):
        self._settings = self._default_settings()
        return self.save()

    @staticmethod
    def get_database_path():
        return DATABASE_FILE

    @staticmethod
    def get_data_dir():
        return DATA_DIR
