"""Configuration management for the board game system."""

import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_data.db")

BOARD_STYLES = {"compact": 1, "standard": 2, "expanded": 3}

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "cache_interval": 5,
    "db_path": DEFAULT_DB_PATH,
}


class ConfigManager:
    """Holds system settings and persists them to a JSON file."""

    def __init__(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        if not os.path.isfile(CONFIG_FILE):
            return
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self._settings["board_style"] = style
        interval = data.get("cache_interval")
        if isinstance(interval, int) and not isinstance(interval, bool) and interval > 0:
            self._settings["cache_interval"] = interval
        db_path = data.get("db_path")
        if isinstance(db_path, str) and db_path:
            self._settings["db_path"] = db_path

    def save(self):
        """Persist current settings to disk."""
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as fh:
            json.dump(self._settings, fh, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    @property
    def board_style(self):
        return self._settings["board_style"]

    @property
    def board_spacing(self):
        """Number of spaces between adjacent board cells for the current style."""
        return BOARD_STYLES[self._settings["board_style"]]

    @property
    def cache_interval(self):
        return self._settings["cache_interval"]

    @property
    def db_path(self):
        return self._settings["db_path"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        self._safe_save()
        return True

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self._safe_save()

    def _safe_save(self):
        try:
            self.save()
        except OSError:
            pass
