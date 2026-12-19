"""Application configuration: board display style and optional JSON persistence."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Keeps user-adjustable settings; persists them to JSON when a path is given."""

    def __init__(self, config_path=None):
        self._config_path = config_path
        self._settings = {"display_style": DEFAULT_DISPLAY_STYLE}
        if config_path is not None:
            self._load()

    def _load(self):
        try:
            with open(self._config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            style = data.get("display_style")
            if style in DISPLAY_STYLES:
                self._settings["display_style"] = style

    def save(self):
        """Persist settings; returns False when no path is configured or writing fails."""
        if self._config_path is None:
            return False
        try:
            directory = os.path.dirname(os.path.abspath(self._config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self._config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_display_style(self):
        return self._settings["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        self.save()
        return True

    def reset_to_default(self):
        self._settings = {"display_style": DEFAULT_DISPLAY_STYLE}
        self.save()

    def get_setting(self, key, default=None):
        return self._settings.get(key, default)
