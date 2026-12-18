"""System configuration storage (display style, profile limits, database path)."""
import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 20

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)
RUNTIME_DIR = os.path.join(PROJECT_ROOT, "runtime")
DEFAULT_DB_PATH = os.path.join(RUNTIME_DIR, "board_games.db")
DEFAULT_CONFIG_PATH = os.path.join(RUNTIME_DIR, "config.json")


class ConfigManager:
    """Loads and stores system configuration as a JSON file."""

    def __init__(self, config_path=None, db_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._db_path = db_path or DEFAULT_DB_PATH
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.load()

    def load(self):
        """Load settings from disk. Returns True when a file was read."""
        if not os.path.exists(self.config_path):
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
        max_profiles = data.get("max_player_profiles")
        if isinstance(max_profiles, int) and not isinstance(max_profiles, bool):
            if 1 <= max_profiles <= 1000:
                self.max_player_profiles = max_profiles
        return True

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "display_style": self.display_style,
            "max_player_profiles": self.max_player_profiles,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)

    def get_display_style(self):
        return self.display_style

    def set_display_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        normalized = (style or "").strip().lower()
        if normalized not in DISPLAY_STYLES:
            return False
        self.display_style = normalized
        self.save()
        return True

    def get_max_player_profiles(self):
        return self.max_player_profiles

    def get_db_path(self):
        return self._db_path

    def reset_to_defaults(self):
        """Restore default style and profile limit, then persist them."""
        self.display_style = DEFAULT_DISPLAY_STYLE
        self.max_player_profiles = DEFAULT_MAX_PLAYER_PROFILES
        self.save()
