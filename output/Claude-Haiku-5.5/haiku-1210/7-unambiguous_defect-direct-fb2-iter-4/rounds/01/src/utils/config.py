"""Configuration management: board display style, database location and defaults."""

import json
import os

VALID_BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"

_PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_DATA_DIR = os.path.join(_PROJECT_DIR, "data")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DEFAULT_DATA_DIR, "battle.db")


def default_settings():
    return {
        "board_style": DEFAULT_BOARD_STYLE,
        "db_path": DEFAULT_DB_PATH,
    }


class ConfigManager:
    """Loads and stores system settings in a JSON file.

    Constructing the manager only reads the file (if present); nothing is written
    until save() or reset_to_default() is called.
    """

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = default_settings()
        self.load()

    def load(self):
        """Load settings from disk. Invalid or missing files keep defaults."""
        if not os.path.isfile(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_style")
        if style in VALID_BOARD_STYLES:
            self._settings["board_style"] = style
        db_path = data.get("db_path")
        if isinstance(db_path, str) and db_path:
            self._settings["db_path"] = db_path
        return True

    def save(self):
        """Persist settings to disk."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        return True

    def get_setting(self, key, default=None):
        return self._settings.get(key, default)

    def get_board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        if style not in VALID_BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def get_db_path(self):
        return self._settings["db_path"]

    def set_db_path(self, path):
        if not isinstance(path, str) or not path:
            return False
        self._settings["db_path"] = path
        return True

    def reset_to_default(self):
        """Restore default settings and try to persist them."""
        self._settings = default_settings()
        try:
            self.save()
        except OSError:
            pass
        return True
