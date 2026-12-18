"""System configuration management."""
import json
import os


DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
DEFAULT_DISPLAY_STYLE = "standard"
MAX_PLAYERS = 10


class ConfigManager:
    """Holds system-level settings such as board display style and player limit."""

    def __init__(self, config_path=None):
        self.config_path = config_path
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_players = MAX_PLAYERS
        if config_path:
            self.load()

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        return True

    def next_display_style(self):
        index = DISPLAY_STYLES.index(self.display_style)
        self.display_style = DISPLAY_STYLES[(index + 1) % len(DISPLAY_STYLES)]
        return self.display_style

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_players = MAX_PLAYERS
        self.save()

    def load(self):
        if not self.config_path or not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return False
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style
        return True

    def save(self):
        if not self.config_path:
            return False
        data = {"display_style": self.display_style, "max_players": self.max_players}
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True
