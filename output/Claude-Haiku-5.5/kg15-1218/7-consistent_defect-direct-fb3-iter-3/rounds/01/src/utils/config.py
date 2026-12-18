"""Configuration management with JSON persistence."""

import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_CONFIG = {
    "board_style": "standard",
    "db_path": os.path.join("board_game_data", "battle_records.db"),
}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or os.path.join("board_game_data", "config.json")
        self.settings = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        """Load settings from disk, falling back to defaults on any problem."""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    self.settings.update(data)
            except (OSError, ValueError):
                self.settings = dict(DEFAULT_CONFIG)
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_CONFIG["board_style"]

    def save(self):
        """Persist current settings to disk."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    def get_board_style(self):
        return self.settings.get("board_style", DEFAULT_CONFIG["board_style"])

    def set_board_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        if style not in BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def get_db_path(self):
        return self.settings.get("db_path", DEFAULT_CONFIG["db_path"])

    def reset_to_defaults(self):
        """Restore default settings and persist them."""
        self.settings = dict(DEFAULT_CONFIG)
        self.save()
