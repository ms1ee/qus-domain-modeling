"""System configuration: display style, profile limits and persistence."""
import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Holds system settings. Settings are persisted to JSON only when a path is given."""

    def __init__(self, config_path=None):
        self.config_path = config_path
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        if config_path and os.path.exists(config_path):
            self.load()

    def load(self):
        """Load settings from the JSON file. Returns True when the file was read."""
        if not self.config_path:
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style
        limit = data.get("max_player_profiles")
        if isinstance(limit, int) and limit > 0:
            self.max_player_profiles = limit
        return True

    def save(self):
        """Persist settings to the JSON file. Returns True when written."""
        if not self.config_path:
            return False
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "display_style": self.display_style,
            "max_player_profiles": self.max_player_profiles,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return True

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        """Switch board display style. Returns False for unknown styles."""
        if not isinstance(style, str):
            return False
        style = style.strip().lower()
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        return True

    def get_max_player_profiles(self):
        return self.max_player_profiles

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.save()
