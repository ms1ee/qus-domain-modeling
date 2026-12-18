"""System configuration management (board style, exit state, paths)."""

import json
import os
import time

MAX_PLAYER_PROFILES = 10
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNTIME_DIR = os.path.join(BASE_DIR, "runtime")
DEFAULT_CONFIG_PATH = os.path.join(RUNTIME_DIR, "system_config.json")
DEFAULT_DB_PATH = os.path.join(RUNTIME_DIR, "battle_data.db")


class ConfigManager:
    """Stores system settings in a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.max_player_profiles = MAX_PLAYER_PROFILES
        self._data = self._defaults()
        self.load()

    @staticmethod
    def _defaults():
        return {"board_style": DEFAULT_BOARD_STYLE, "last_exit_time": None}

    def load(self):
        data = self._defaults()
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                data.update(loaded)
        except (OSError, ValueError):
            pass
        if data.get("board_style") not in BOARD_STYLES:
            data["board_style"] = DEFAULT_BOARD_STYLE
        self._data = data
        return data

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_board_style(self):
        return self._data.get("board_style", DEFAULT_BOARD_STYLE)

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._data["board_style"] = style
        return self.save()

    def get_last_exit_time(self):
        return self._data.get("last_exit_time")

    def record_exit(self):
        self._data["last_exit_time"] = time.time()
        return self.save()

    def reset(self):
        self._data = self._defaults()
        return self.save()
