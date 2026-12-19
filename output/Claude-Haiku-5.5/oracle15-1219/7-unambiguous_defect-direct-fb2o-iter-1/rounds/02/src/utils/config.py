"""Configuration management: display style, database location and defaults."""

import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNTIME_DIR = os.path.join(PROJECT_ROOT, "runtime")
CONFIG_PATH = os.path.join(RUNTIME_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(RUNTIME_DIR, "battle_records.db")

DISPLAY_STYLES = ("compact", "standard", "expanded")

DEFAULT_CONFIG = {
    "display_style": "standard",
    "db_path": DEFAULT_DB_PATH,
    "max_players": 100,
    "cache_interval": 5,
}


class ConfigManager:
    """Loads and stores system settings in a JSON file with safe defaults."""

    def __init__(self, config_path=None):
        self.config_path = config_path or CONFIG_PATH
        self._config = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        """Load settings from disk; invalid or missing files fall back to defaults."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                if key in data:
                    self._config[key] = data[key]
        if self._config.get("display_style") not in DISPLAY_STYLES:
            self._config["display_style"] = DEFAULT_CONFIG["display_style"]

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._config, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self._config.get(key, default)

    def set(self, key, value):
        self._config[key] = value
        return self.save()

    def get_display_style(self):
        return self._config.get("display_style", DEFAULT_CONFIG["display_style"])

    def set_display_style(self, style):
        """Switch board display style. Returns False for unknown styles."""
        if style not in DISPLAY_STYLES:
            return False
        return self.set("display_style", style)

    def get_db_path(self):
        return self._config.get("db_path", DEFAULT_DB_PATH)

    def get_max_players(self):
        return int(self._config.get("max_players", DEFAULT_CONFIG["max_players"]))

    def get_cache_interval(self):
        return int(self._config.get("cache_interval", DEFAULT_CONFIG["cache_interval"]))

    def reset_to_defaults(self):
        """Restore all settings to their default values."""
        self._config = dict(DEFAULT_CONFIG)
        return self.save()
