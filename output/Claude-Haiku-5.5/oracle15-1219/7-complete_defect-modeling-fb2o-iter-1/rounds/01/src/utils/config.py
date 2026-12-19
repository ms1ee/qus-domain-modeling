"""System configuration: board display style and data version, persisted as JSON."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "config.json")


class ConfigManager:
    DISPLAY_STYLES = ("compact", "standard", "expanded")
    DEFAULT_DISPLAY_STYLE = "standard"
    DEFAULT_DATA_VERSION = "1.0"

    def __init__(self):
        self.config_path = DEFAULT_CONFIG_PATH
        self._display_style = self.DEFAULT_DISPLAY_STYLE
        self._data_version = self.DEFAULT_DATA_VERSION
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("displayStyle")
        if style in self.DISPLAY_STYLES:
            self._display_style = style
        version = data.get("dataVersion")
        if isinstance(version, str) and version:
            self._data_version = version

    def get_display_style(self):
        return self._display_style

    def set_display_style(self, style):
        """Set the board display style. Returns False if the style is unknown."""
        if style not in self.DISPLAY_STYLES:
            return False
        self._display_style = style
        return True

    def get_data_version(self):
        return self._data_version

    def reset(self):
        """Revert all configuration to default values (in memory)."""
        self._display_style = self.DEFAULT_DISPLAY_STYLE
        self._data_version = self.DEFAULT_DATA_VERSION

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        payload = {"displayStyle": self._display_style, "dataVersion": self._data_version}
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
