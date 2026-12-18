"""System configuration management (display style and data version)."""

import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DATA_VERSION = "1.0"


class ConfigManager:
    """Holds system-level configuration. Persistence to JSON is optional."""

    def __init__(self):
        self.config_id = "default"
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.data_version = DATA_VERSION

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        """Set board display style. Returns True on success."""
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        return True

    def reset_to_default(self):
        """Revert configuration to its default state."""
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.data_version = DATA_VERSION

    def to_dict(self):
        return {
            "config_id": self.config_id,
            "display_style": self.display_style,
            "data_version": self.data_version,
        }

    def save(self, path):
        """Persist configuration to a JSON file."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)

    def load(self, path):
        """Load configuration from a JSON file. Returns True if loaded."""
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return False
        style = data.get("display_style", DEFAULT_DISPLAY_STYLE)
        if style in DISPLAY_STYLES:
            self.display_style = style
        self.data_version = data.get("data_version", DATA_VERSION)
        self.config_id = data.get("config_id", self.config_id)
        return True
