"""System configuration: board display style and profile settings."""
import json
import os

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"
DEFAULT_MAX_PROFILES = 10


class ConfigManager:
    """Holds system settings and optionally persists them to a JSON file."""

    def __init__(self, config_file=None):
        self.config_file = config_file
        self.board_display_style = DEFAULT_BOARD_STYLE
        self.max_stored_player_profiles = DEFAULT_MAX_PROFILES
        self.load()

    def load(self):
        if not self.config_file or not os.path.exists(self.config_file):
            return False
        try:
            with open(self.config_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_display_style")
        if style in BOARD_STYLES:
            self.board_display_style = style
        return True

    def save(self):
        if not self.config_file:
            return False
        directory = os.path.dirname(os.path.abspath(self.config_file))
        os.makedirs(directory, exist_ok=True)
        data = {
            "board_display_style": self.board_display_style,
            "max_stored_player_profiles": self.max_stored_player_profiles,
        }
        with open(self.config_file, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        return True

    def get_board_style(self):
        return self.board_display_style

    def set_board_style(self, style):
        style = str(style).lower()
        if style not in BOARD_STYLES:
            raise ValueError(f"unknown board style: {style}")
        self.board_display_style = style
        self.save()
        return True

    def reset_to_defaults(self):
        self.board_display_style = DEFAULT_BOARD_STYLE
        self.max_stored_player_profiles = DEFAULT_MAX_PROFILES
        self.save()
        return True
