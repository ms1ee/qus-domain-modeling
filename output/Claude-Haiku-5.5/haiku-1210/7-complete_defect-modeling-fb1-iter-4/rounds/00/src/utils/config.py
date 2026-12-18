"""Persistent system configuration (board display style)."""
import json
import os

DEFAULT_CONFIG_PATH = os.path.join(os.getcwd(), "board_game_config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_CONFIG = {"board_display_style": "standard"}


class ConfigManager:
    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = dict(DEFAULT_CONFIG)
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if isinstance(data, dict) and data.get("board_display_style") in BOARD_STYLES:
            self._data["board_display_style"] = data["board_display_style"]

    def save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_board_style(self):
        return self._data["board_display_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._data["board_display_style"] = style
        self.save()
        return True

    def reset(self):
        self._data = dict(DEFAULT_CONFIG)
        self.save()
