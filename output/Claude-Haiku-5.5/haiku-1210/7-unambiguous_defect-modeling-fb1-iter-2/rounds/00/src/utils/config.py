"""System configuration management with JSON persistence."""
import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_MAX_PLAYER_PROFILES = 20
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_CONFIG_PATH = os.path.join("data", "system_config.json")


class ConfigManager:
    """Holds system settings: player profile limit and board display style."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.board_display_style = DEFAULT_DISPLAY_STYLE
        self.load()

    def load(self):
        """Load settings from disk. Returns True if a file was read."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        limit = data.get("max_player_profiles")
        if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0:
            self.max_player_profiles = limit
        style = data.get("board_display_style")
        if style in DISPLAY_STYLES:
            self.board_display_style = style
        return True

    def save(self):
        """Persist settings to disk."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "max_player_profiles": self.max_player_profiles,
            "board_display_style": self.board_display_style,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    def get_max_player_profiles(self):
        return self.max_player_profiles

    def get_board_display_style(self):
        return self.board_display_style

    def set_board_display_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        if style not in DISPLAY_STYLES:
            return False
        self.board_display_style = style
        self.save()
        return True

    def reset_to_defaults(self):
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.board_display_style = DEFAULT_DISPLAY_STYLE
        self.save()
