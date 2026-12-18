"""System configuration with optional JSON persistence."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")

DEFAULTS = {
    "display_style": "standard",
    "unfinished_game_id": None,
    "last_exit_time": None,
}


class ConfigManager:
    """Stores system settings. Persists to JSON only when a path is given."""

    def __init__(self, config_path=None):
        self.config_path = config_path
        self._data = dict(DEFAULTS)
        self.load()

    def load(self):
        if not self.config_path or not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(stored, dict):
            for key in DEFAULTS:
                if key in stored:
                    self._data[key] = stored[key]

    def save(self):
        if not self.config_path:
            return
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value
        self.save()

    def get_display_style(self):
        return self._data.get("display_style", "standard")

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            raise ValueError(f"unknown display style: {style}")
        self.set("display_style", style)

    def reset(self):
        self._data = dict(DEFAULTS)
        self.save()
