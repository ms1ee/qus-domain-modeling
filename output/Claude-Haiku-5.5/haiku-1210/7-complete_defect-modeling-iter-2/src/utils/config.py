"""System configuration: display style, cache interval and last exit time."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {
    "compact": "紧凑模式",
    "standard": "标准模式",
    "expanded": "扩展模式",
}


class ConfigManager:
    """Keeps settings in memory, optionally persisted to a JSON file."""

    DEFAULTS = {
        "display_style": "standard",
        "cache_interval": 5,
        "last_exit_time": None,
    }

    def __init__(self, path=None):
        self._path = path
        self._data = dict(self.DEFAULTS)
        if path and os.path.exists(path):
            self._load()

    def _load(self):
        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                self._data.update(loaded)
        except (OSError, ValueError):
            pass
        if self._data.get("display_style") not in DISPLAY_STYLES:
            self._data["display_style"] = self.DEFAULTS["display_style"]

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value

    def get_display_style(self):
        style = self._data.get("display_style", "standard")
        return style if style in DISPLAY_STYLES else "standard"

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._data["display_style"] = style
        return True

    def reset(self):
        """Revert all settings to their default values."""
        self._data = dict(self.DEFAULTS)

    def save(self):
        if not self._path:
            return False
        try:
            directory = os.path.dirname(os.path.abspath(self._path))
            os.makedirs(directory, exist_ok=True)
            with open(self._path, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False
