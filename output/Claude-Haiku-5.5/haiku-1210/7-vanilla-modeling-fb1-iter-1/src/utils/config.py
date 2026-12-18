"""Configuration and global constants for the board game system."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
MAX_PLAYERS = 10
MOVE_CACHE_BATCH_SIZE = 5


class ConfigManager:
    """Stores user-adjustable system settings in a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = {"display_style": DEFAULT_DISPLAY_STYLE}
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            self._settings.update(data)
        if self._settings.get("display_style") not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_DISPLAY_STYLE

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        return self.save()

    def get_display_style(self):
        style = self._settings.get("display_style", DEFAULT_DISPLAY_STYLE)
        return style if style in DISPLAY_STYLES else DEFAULT_DISPLAY_STYLE

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        return self.set("display_style", style)

    def reset_to_defaults(self):
        self._settings = {"display_style": DEFAULT_DISPLAY_STYLE}
        return self.save()
