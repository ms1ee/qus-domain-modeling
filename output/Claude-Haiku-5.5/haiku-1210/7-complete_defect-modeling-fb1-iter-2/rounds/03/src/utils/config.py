"""Persistent system configuration: display style, unfinished battle tracking and exit time."""

import json
import os
import time

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "game_data")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_DATA_DIR, "system_config.json")


def _default_data():
    return {
        "display_style": DEFAULT_DISPLAY_STYLE,
        "unfinished_battle_id": None,
        "last_exit_time": None,
    }


class ConfigManager:
    """Stores system settings in a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = _default_data()
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
        except (OSError, ValueError):
            return
        if isinstance(loaded, dict):
            self._data.update({k: v for k, v in loaded.items() if k in self._data})
        if self._data.get("display_style") not in DISPLAY_STYLES:
            self._data["display_style"] = DEFAULT_DISPLAY_STYLE

    def _save(self):
        directory = os.path.dirname(self.config_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=2)

    def get_display_style(self):
        return self._data["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._data["display_style"] = style
        self._save()
        return True

    def get_unfinished_battle_id(self):
        return self._data["unfinished_battle_id"]

    def set_unfinished_battle_id(self, battle_id):
        self._data["unfinished_battle_id"] = battle_id
        self._save()

    def get_last_exit_time(self):
        return self._data["last_exit_time"]

    def set_last_exit_time(self, timestamp=None):
        self._data["last_exit_time"] = time.time() if timestamp is None else timestamp
        self._save()

    def reset(self):
        """Restore the default state of all settings."""
        self._data = _default_data()
        self._save()
