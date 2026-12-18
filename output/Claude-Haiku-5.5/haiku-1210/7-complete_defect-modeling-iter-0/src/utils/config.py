"""System configuration persistence (display style, last exit state)."""
import json
import os

DEFAULT_CONFIG_PATH = "boardgame_config.json"
DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class ConfigManager:
    """Stores system settings in a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = self._defaults()
        self._load()

    @staticmethod
    def _defaults():
        return {"display_style": "standard", "last_exit_state": None}

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
        except (OSError, ValueError):
            return
        if isinstance(loaded, dict):
            self._data.update(loaded)
        if self._data.get("display_style") not in DISPLAY_STYLES:
            self._data["display_style"] = "standard"

    def save(self):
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

    def get_display_style(self):
        style = self._data.get("display_style", "standard")
        return style if style in DISPLAY_STYLES else "standard"

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        return self.set("display_style", style)

    def get_last_exit_state(self):
        return self._data.get("last_exit_state")

    def set_last_exit_state(self, state):
        return self.set("last_exit_state", state)

    def reset(self):
        self._data = self._defaults()
        return self.save()
