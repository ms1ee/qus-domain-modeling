"""System configuration management (board display style and default state)."""
import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}
DEFAULT_DISPLAY_STYLE = "standard"


class ConfigManager:
    """Manages system configuration. Persists to a JSON file when a path is given."""

    def __init__(self, config_path=None):
        self.config_path = config_path
        self.display_style = DEFAULT_DISPLAY_STYLE
        if config_path and os.path.exists(config_path):
            self.load()

    @property
    def default_state(self):
        """True when all settings are at their default values."""
        return self.display_style == DEFAULT_DISPLAY_STYLE

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        return True

    def cycle_display_style(self):
        index = DISPLAY_STYLES.index(self.display_style)
        self.display_style = DISPLAY_STYLES[(index + 1) % len(DISPLAY_STYLES)]
        return self.display_style

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE

    def load(self):
        if not self.config_path:
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style
        return True

    def save(self):
        if not self.config_path:
            return False
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump({"display_style": self.display_style}, handle,
                          ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True
