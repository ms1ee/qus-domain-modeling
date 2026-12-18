"""System configuration: display style and last exit time, persisted as JSON."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_CONFIG = {"display_style": "standard", "last_exit_time": None}


class ConfigManager:
    def __init__(self, config_path=None):
        self.config_path = config_path
        self._data = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        if not self.config_path or not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                stored = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(stored, dict):
            return
        if stored.get("display_style") in DISPLAY_STYLES:
            self._data["display_style"] = stored["display_style"]
        last = stored.get("last_exit_time")
        if isinstance(last, (int, float)):
            self._data["last_exit_time"] = float(last)

    def save(self):
        if not self.config_path:
            return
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
        self.save()
        return True

    def get_last_exit_time(self):
        return self._data["last_exit_time"]

    def set_last_exit_time(self, timestamp):
        self._data["last_exit_time"] = timestamp
        self.save()

    def reset_to_defaults(self):
        self._data = dict(DEFAULT_CONFIG)
        self.save()
