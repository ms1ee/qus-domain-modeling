"""System configuration management for the board game platform."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "battle_data")

BOARD_STYLES = ("compact", "standard", "expanded")
BOARD_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "db_path": os.path.join(DATA_DIR, "battle.db"),
    "log_path": os.path.join(DATA_DIR, "operations.log"),
    "cache_interval": 5,
}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or os.path.join(DATA_DIR, "config.json")
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        if not os.path.isfile(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        interval = self._settings.get("cache_interval")
        if not isinstance(interval, int) or interval < 1:
            self._settings["cache_interval"] = DEFAULT_SETTINGS["cache_interval"]

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    @property
    def board_style(self):
        return self._settings["board_style"]

    @board_style.setter
    def board_style(self, value):
        if value not in BOARD_STYLES:
            raise ValueError("无效的棋盘显示样式")
        self._settings["board_style"] = value
        self.save()

    @property
    def db_path(self):
        return self._settings["db_path"]

    @property
    def log_path(self):
        return self._settings["log_path"]

    @property
    def cache_interval(self):
        return self._settings["cache_interval"]

    def reset(self):
        """Restore default settings and persist them."""
        self._settings = dict(DEFAULT_SETTINGS)
        return self.save()
