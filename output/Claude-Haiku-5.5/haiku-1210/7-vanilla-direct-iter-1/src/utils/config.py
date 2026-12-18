"""System configuration persisted as a small JSON file."""

import json
import os

CONFIG_FILE_NAME = "boardgame_config.json"
VALID_BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Holds display and system settings, with defaults and JSON persistence."""

    def __init__(self):
        self.config_path = os.path.join(os.getcwd(), CONFIG_FILE_NAME)
        self.settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for key in DEFAULT_SETTINGS:
            if key in data:
                self.settings[key] = data[key]
        if self.settings.get("board_style") not in VALID_BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        return self.save()

    def get_board_style(self):
        style = self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])
        return style if style in VALID_BOARD_STYLES else DEFAULT_SETTINGS["board_style"]

    def set_board_style(self, style):
        if style not in VALID_BOARD_STYLES:
            return False
        return self.set("board_style", style)

    def reset_to_default(self):
        self.settings = dict(DEFAULT_SETTINGS)
        return self.save()
