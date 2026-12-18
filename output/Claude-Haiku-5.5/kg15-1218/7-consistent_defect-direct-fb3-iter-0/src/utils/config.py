"""System configuration management with JSON persistence."""

import json
import os

DEFAULT_CONFIG_PATH = os.path.join("data", "system_config.json")
DEFAULT_DB_PATH = os.path.join("data", "boardgame.db")

# Number of extra spaces placed after each cell symbol for each display style.
STYLE_SPACING = {"compact": 0, "standard": 1, "expanded": 2}
BOARD_STYLES = tuple(STYLE_SPACING.keys())
DEFAULT_BOARD_STYLE = "standard"


class ConfigManager:
    """Holds runtime settings and persists them to a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = {"board_style": DEFAULT_BOARD_STYLE, "db_path": DEFAULT_DB_PATH}
        self.load()

    def load(self):
        """Load settings from disk. Returns True when a file was read."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return False
        if isinstance(data, dict):
            for key in self._settings:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_BOARD_STYLE
        return True

    def save(self):
        """Persist settings to disk."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._settings, handle, ensure_ascii=False, indent=2)

    @property
    def board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        """Switch the board display style. Returns False for unknown styles."""
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    @property
    def db_path(self):
        return self._settings["db_path"]

    def reset_to_defaults(self):
        """Revert user-facing settings to their default values (database path is kept)."""
        self._settings["board_style"] = DEFAULT_BOARD_STYLE
