"""System configuration management (display style, last exit time)."""

import json
import os
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "board_game_config.json")
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "board_game.db")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}

_DEFAULTS = {
    "display_style": "standard",
    "last_exit_time": None,
}


class ConfigManager:
    """Stores system configuration (SystemConfig) in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = dict(_DEFAULTS)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(loaded, dict):
            for key in _DEFAULTS:
                if key in loaded:
                    self._data[key] = loaded[key]
        if self._data.get("display_style") not in DISPLAY_STYLES:
            self._data["display_style"] = _DEFAULTS["display_style"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)

    def get_display_style(self):
        return self._data.get("display_style", "standard")

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._data["display_style"] = style
        self.save()
        return True

    def get_last_exit_time(self):
        return self._data.get("last_exit_time")

    def record_exit(self, timestamp=None):
        self._data["last_exit_time"] = time.time() if timestamp is None else timestamp
        self.save()

    def reset_to_defaults(self):
        self._data = dict(_DEFAULTS)
        self.save()
