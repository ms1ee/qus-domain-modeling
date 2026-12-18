"""System configuration: display style, player limits and storage locations."""
import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(BASE_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DEFAULT_DATA_DIR, "game_data.db")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_DATA_DIR, "config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Holds system settings and persists the user-adjustable ones to JSON."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH, database_path=DEFAULT_DB_PATH):
        self.config_path = config_path
        self.database_path = database_path
        self.max_player_profiles = MAX_PLAYER_PROFILES
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.load()

    def load(self):
        if not os.path.isfile(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        style = data.get("display_style") if isinstance(data, dict) else None
        if style in DISPLAY_STYLES:
            self.display_style = style
        return True

    def save(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.config_path)), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump({"display_style": self.display_style}, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = MAX_PLAYER_PROFILES
        self.save()
