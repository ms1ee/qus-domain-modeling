"""System configuration: board display style and optional JSON persistence."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"display_style": "standard", "data_version": "1.0"}


class ConfigManager:
    """Holds system settings. Persistence happens only when a config path is given."""

    def __init__(self, config_path=None):
        self.config_path = config_path
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from the JSON file if it exists. Returns True when loaded."""
        if not self.config_path or not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            style = data.get("display_style")
            if style in DISPLAY_STYLES:
                self._settings["display_style"] = style
            version = data.get("data_version")
            if isinstance(version, str):
                self._settings["data_version"] = version
        return True

    def save(self):
        """Persist settings to disk. Returns False when no path is configured or on failure."""
        if not self.config_path:
            return False
        directory = os.path.dirname(os.path.abspath(self.config_path))
        try:
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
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
        return True

    def cycle_display_style(self):
        """Switch to the next display style (compact -> standard -> expanded -> compact)."""
        index = DISPLAY_STYLES.index(self.get_display_style())
        new_style = DISPLAY_STYLES[(index + 1) % len(DISPLAY_STYLES)]
        self._settings["display_style"] = new_style
        return new_style

    def get_setting(self, key, default=None):
        return self._settings.get(key, default)

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
