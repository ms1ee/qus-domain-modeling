"""Persistent system configuration: board display style and database location."""

import json
import os

DEFAULT_CONFIG_FILE = os.path.join(os.getcwd(), "boardgame_config.json")
DEFAULT_DB_FILE = os.path.join(os.getcwd(), "boardgame_data.db")
BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "db_path": DEFAULT_DB_FILE,
}


class ConfigManager:
    """Loads, stores and resets system settings."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_FILE
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    def get_board_style(self):
        return self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def get_db_path(self):
        return self.settings.get("db_path", DEFAULT_DB_FILE)

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
