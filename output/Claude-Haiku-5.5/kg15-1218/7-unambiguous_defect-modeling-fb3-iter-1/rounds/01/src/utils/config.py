"""System configuration management: display style, profile limits and exit state."""
import json
import os
from datetime import datetime

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 10
MIN_PLAYER_PROFILES = 2
MAX_PLAYER_PROFILES_LIMIT = 50

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(_PROJECT_ROOT, "gamedata")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")
DEFAULT_EXPORT_PATH = os.path.join(DATA_DIR, "exports", "statistics.csv")


class ConfigManager:
    """Loads and stores system-wide settings in a small JSON file."""

    def __init__(self):
        self.config_path = DEFAULT_CONFIG_PATH
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.last_exit_time = None
        self.load()

    def load(self):
        """Load settings from disk. Invalid or missing values fall back to defaults."""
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
        max_profiles = data.get("max_player_profiles")
        if isinstance(max_profiles, int) and MIN_PLAYER_PROFILES <= max_profiles <= MAX_PLAYER_PROFILES_LIMIT:
            self.max_player_profiles = max_profiles
        last_exit = data.get("last_exit_time")
        if isinstance(last_exit, str):
            try:
                self.last_exit_time = datetime.fromisoformat(last_exit)
            except ValueError:
                self.last_exit_time = None
        return True

    def save(self):
        """Persist settings to disk. Returns True on success."""
        data = {
            "display_style": self.display_style,
            "max_player_profiles": self.max_player_profiles,
            "last_exit_time": self.last_exit_time.isoformat() if self.last_exit_time else None,
        }
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        return self.save()

    def set_max_player_profiles(self, count):
        if not isinstance(count, int) or not MIN_PLAYER_PROFILES <= count <= MAX_PLAYER_PROFILES_LIMIT:
            return False
        self.max_player_profiles = count
        return self.save()

    def mark_exit(self):
        """Record the time of the last system exit."""
        self.last_exit_time = datetime.now()
        return self.save()

    def reset_to_defaults(self):
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.last_exit_time = None
        return self.save()
