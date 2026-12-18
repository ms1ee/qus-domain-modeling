"""System configuration management (board display style and default-state tracking)."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Stores system settings. When a config_path is given, settings are persisted as JSON."""

    def __init__(self, config_path=None):
        self.config_path = config_path
        self._settings = self._default_settings()
        if config_path and os.path.exists(config_path):
            self.load()

    @staticmethod
    def _default_settings():
        return {"display_style": DEFAULT_DISPLAY_STYLE}

    @property
    def display_style(self):
        return self._settings["display_style"]

    @property
    def is_default_state(self):
        return self._settings == self._default_settings()

    def set_display_style(self, style):
        """Switch board display style. Returns False if the style is unknown."""
        if not isinstance(style, str):
            return False
        style = style.strip().lower()
        if style not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        self.save()
        return True

    def reset_to_default(self):
        self._settings = self._default_settings()
        self.save()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self._settings["display_style"] = style

    def save(self):
        if not self.config_path:
            return
        directory = os.path.dirname(os.path.abspath(self.config_path))
        try:
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            pass
