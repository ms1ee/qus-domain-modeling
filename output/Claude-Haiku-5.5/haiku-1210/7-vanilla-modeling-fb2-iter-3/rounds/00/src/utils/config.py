"""System configuration management.

Settings are persisted as a small JSON file. Only standard library modules are used.
"""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_data.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {
    "compact": "紧凑模式 (compact)",
    "standard": "标准模式 (standard)",
    "expanded": "扩展模式 (expanded)",
}

DEFAULT_SETTINGS = {
    "display_style": "standard",
    "cache_interval": 5,
    "last_exit_time": None,
}


class ConfigManager:
    """Loads, stores and resets system settings."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.db_path = DEFAULT_DB_PATH
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk. Returns True when a file was read."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("display_style") not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_SETTINGS["display_style"]
        return True

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self._settings, fh, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        value = self._settings.get(key, default)
        return default if value is None else value

    def set(self, key, value):
        self._settings[key] = value
        self.save()

    @property
    def display_style(self):
        return self.get("display_style", DEFAULT_SETTINGS["display_style"])

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.set("display_style", style)
        return True

    def reset(self):
        """Restore default settings."""
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()
