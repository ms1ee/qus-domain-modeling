"""Persistent system configuration: board display style and last-exit state."""

import copy
import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "board_style": "standard",
    "last_exit_unfinished_battles": 0,
    "last_exit_time": None,
}


def default_data_dir():
    """Return the project-level data directory (<project>/data)."""
    src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.normpath(os.path.join(src_dir, "..", "data"))


class ConfigManager:
    """Loads and saves system settings as JSON; falls back to defaults on errors."""

    def __init__(self, path=None):
        self.path = path or os.path.join(default_data_dir(), "config.json")
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            self._settings.update(data)
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        return self.save()

    @property
    def board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        return self.set("board_style", style)

    def reset_to_defaults(self):
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        return self.save()
