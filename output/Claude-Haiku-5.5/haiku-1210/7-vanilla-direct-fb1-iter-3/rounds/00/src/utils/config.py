"""System configuration management."""

import json
import os


class ConfigManager:
    """Holds system settings such as the board display style.

    Creating an instance performs no I/O. Use load()/save() to persist settings.
    """

    DISPLAY_STYLES = ("compact", "standard", "expanded")
    DEFAULT_SETTINGS = {"display_style": "standard"}

    def __init__(self):
        self._settings = dict(self.DEFAULT_SETTINGS)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value

    def get_display_style(self):
        style = self._settings.get("display_style", "standard")
        return style if style in self.DISPLAY_STYLES else "standard"

    def set_display_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        if style not in self.DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        return True

    def reset_to_default(self):
        self._settings = dict(self.DEFAULT_SETTINGS)

    def to_dict(self):
        return dict(self._settings)

    def load(self, path):
        """Load settings from a JSON file. Returns False if the file is missing or invalid."""
        if not path or not os.path.isfile(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        self.reset_to_default()
        for key, value in data.items():
            if key == "display_style" and value not in self.DISPLAY_STYLES:
                continue
            self._settings[key] = value
        return True

    def save(self, path):
        """Save settings to a JSON file. Returns True on success."""
        if not path:
            return False
        try:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False
