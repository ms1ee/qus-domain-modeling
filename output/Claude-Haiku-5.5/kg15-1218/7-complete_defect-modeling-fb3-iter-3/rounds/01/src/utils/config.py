"""Persistent system configuration (display mode, database location, exit state)."""

import json
import os
import time

DISPLAY_MODES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_MODE = "standard"
DEFAULT_CONFIG_FILE = "board_game_config.json"
DEFAULT_DATABASE_FILE = "board_game.db"


class ConfigManager:
    """Stores system settings in a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or os.path.join(os.getcwd(), DEFAULT_CONFIG_FILE)
        self._data = self._default_data()
        self.load()

    def _default_data(self):
        return {
            "display_mode": DEFAULT_DISPLAY_MODE,
            "database_path": os.path.join(os.getcwd(), DEFAULT_DATABASE_FILE),
            "last_exit_time": None,
            "unfinished_game_ids": [],
        }

    def load(self):
        """Load configuration from disk. Invalid or missing files fall back to defaults."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in self._data:
                if key in data:
                    self._data[key] = data[key]
        if self._data.get("display_mode") not in DISPLAY_MODES:
            self._data["display_mode"] = DEFAULT_DISPLAY_MODE
        return True

    def save(self):
        """Persist configuration to disk."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        return self.save()

    @property
    def display_mode(self):
        return self._data.get("display_mode", DEFAULT_DISPLAY_MODE)

    def set_display_mode(self, mode):
        if mode not in DISPLAY_MODES:
            return False
        self._data["display_mode"] = mode
        self.save()
        return True

    @property
    def database_path(self):
        return self._data.get("database_path")

    def record_exit(self, unfinished_game_ids):
        """Remember the time of the last exit and the unfinished battles."""
        self._data["last_exit_time"] = time.time()
        self._data["unfinished_game_ids"] = list(unfinished_game_ids)
        return self.save()

    @property
    def last_exit_time(self):
        return self._data.get("last_exit_time")

    def reset_to_defaults(self):
        self._data = self._default_data()
        return self.save()
