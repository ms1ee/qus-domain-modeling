"""System configuration management (display style and profile limits)."""

import json
import os

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Stores user-adjustable settings in a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._display_style = DEFAULT_DISPLAY_STYLE
        self._max_player_profiles = MAX_PLAYER_PROFILES
        self._load()

    def _load(self):
        if not os.path.isfile(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self._display_style = style

    @property
    def display_style(self):
        return self._display_style

    @property
    def max_player_profiles(self):
        return self._max_player_profiles

    def set_display_style(self, style):
        """Switch board display style. Returns False for unknown styles."""
        normalized = str(style).strip().lower()
        if normalized not in DISPLAY_STYLES:
            return False
        self._display_style = normalized
        self.save()
        return True

    def reset_to_defaults(self):
        self._display_style = DEFAULT_DISPLAY_STYLE
        self._max_player_profiles = MAX_PLAYER_PROFILES
        self.save()

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "display_style": self._display_style,
            "max_player_profiles": self._max_player_profiles,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
