"""System configuration persistence (JSON file) and default paths."""
import json
import os

_UTILS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(_UTILS_DIR, "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DATABASE_PATH = os.path.join(DATA_DIR, "battle_records.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Holds system settings and persists them to a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.max_player_profiles = MAX_PLAYER_PROFILES
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.database_path = DEFAULT_DATABASE_PATH
        self.load()

    def load(self):
        """Load settings from disk. Returns True if a config file was read."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("display_style")
        if style in DISPLAY_STYLES:
            self.display_style = style
        db_path = data.get("database_path")
        if isinstance(db_path, str) and db_path:
            self.database_path = db_path
        return True

    def save(self):
        """Write current settings to disk."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "max_player_profiles": self.max_player_profiles,
            "display_style": self.display_style,
            "database_path": self.database_path,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    def set_display_style(self, style):
        """Switch board display style. Returns False if the style is unknown."""
        if style not in DISPLAY_STYLES:
            return False
        self.display_style = style
        self.save()
        return True

    def reset_to_defaults(self):
        """Restore default settings and persist them."""
        self.max_player_profiles = MAX_PLAYER_PROFILES
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.database_path = DEFAULT_DATABASE_PATH
        self.save()
