"""System configuration management (board display style, persistence)."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "board_game_config.json")
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "board_game_data.db")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Stores system settings in a JSON file and keeps them in memory."""

    def __init__(self, path=None):
        self.path = path or DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk; invalid or missing files fall back to defaults."""
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self.settings["board_style"] = style

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(directory, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(self.settings, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value

    def get_board_style(self):
        style = self.settings.get("board_style", "standard")
        return style if style in BOARD_STYLES else "standard"

    def set_board_style(self, style):
        """Set the board display style. Returns False if the style is unknown."""
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        return True

    def reset(self):
        """Revert all settings to defaults and persist them."""
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
