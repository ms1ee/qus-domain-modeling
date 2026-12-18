"""User-adjustable system configuration with defaults and optional JSON persistence."""
import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"display_style": "standard"}


class ConfigManager:
    def __init__(self):
        self._settings = dict(DEFAULT_SETTINGS)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value

    def get_display_style(self):
        style = self._settings.get("display_style", DEFAULT_SETTINGS["display_style"])
        if style not in DISPLAY_STYLES:
            return DEFAULT_SETTINGS["display_style"]
        return style

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        return True

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)

    def load_from_file(self, path):
        if not path or not os.path.exists(path):
            return False
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict):
            return False
        self._settings.update(data)
        return True

    def save_to_file(self, path):
        if not path:
            return False
        try:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, indent=2, ensure_ascii=False)
            return True
        except OSError:
            return False
