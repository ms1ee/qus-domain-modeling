"""Persistent system configuration management."""

import json
import os
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "board_game.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {
    "compact": "紧凑模式",
    "standard": "标准模式",
    "expanded": "扩展模式",
}
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Stores system settings (for example the board display style) in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = self._default_data()
        self.load()

    @staticmethod
    def _default_data():
        return {"board_display_style": DEFAULT_DISPLAY_STYLE, "updated_at": None}

    def load(self):
        """Load settings from disk. Returns True when the file was read successfully."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_display_style")
        if style in DISPLAY_STYLES:
            self._data["board_display_style"] = style
        self._data["updated_at"] = data.get("updated_at")
        return True

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        self._data["updated_at"] = time.time()
        return self.save()

    def get_display_style(self):
        return self._data.get("board_display_style", DEFAULT_DISPLAY_STYLE)

    def set_display_style(self, style):
        """Switch the board display style. Returns False for unknown styles."""
        if style not in DISPLAY_STYLES:
            return False
        return self.set("board_display_style", style)

    def reset_to_default(self):
        """Revert all settings to their default values."""
        self._data = self._default_data()
        return self.save()
