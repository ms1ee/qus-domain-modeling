"""System configuration management (display preferences and system state)."""
import json
import os
import time

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
DEFAULT_CONFIG_PATH = "board_game_config.json"


class ConfigManager:
    """Stores display preferences in a small JSON file (or only in memory when path is None)."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.config_id = "default"
        self.default_board_style = DEFAULT_BOARD_STYLE
        self.last_reset_time = None
        self._load()

    def _load(self):
        if not self.config_path or not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("default_board_style")
        if style in BOARD_STYLES:
            self.default_board_style = style
        self.last_reset_time = data.get("last_reset_time")

    def save(self):
        if not self.config_path:
            return False
        data = {
            "config_id": self.config_id,
            "default_board_style": self.default_board_style,
            "last_reset_time": self.last_reset_time,
        }
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_board_style(self):
        return self.default_board_style

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.default_board_style = style
        self.save()
        return True

    def reset(self):
        self.default_board_style = DEFAULT_BOARD_STYLE
        self.last_reset_time = time.time()
        self.save()
