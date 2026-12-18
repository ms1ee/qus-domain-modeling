"""System configuration management (display style, profile limit, persisted state)."""
import json
import os

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 20

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data_store")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_data.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")
EXPORT_DIR = os.path.join(DATA_DIR, "exports")


class ConfigManager:
    """Loads and stores system configuration in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = self._default_data()
        self._load()

    @staticmethod
    def _default_data():
        return {
            "display_style": DEFAULT_DISPLAY_STYLE,
            "max_player_profiles": DEFAULT_MAX_PLAYER_PROFILES,
            "last_exit_clean": True,
        }

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(stored, dict):
            return
        style = stored.get("display_style")
        if style in DISPLAY_STYLES:
            self._data["display_style"] = style
        limit = stored.get("max_player_profiles")
        if isinstance(limit, int) and not isinstance(limit, bool) and 1 <= limit <= 1000:
            self._data["max_player_profiles"] = limit
        clean = stored.get("last_exit_clean")
        if isinstance(clean, bool):
            self._data["last_exit_clean"] = clean

    def save(self):
        """Persist configuration. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_display_style(self):
        return self._data["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._data["display_style"] = style
        self.save()
        return True

    def get_max_player_profiles(self):
        return self._data["max_player_profiles"]

    def set_max_player_profiles(self, limit):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 1000:
            return False
        self._data["max_player_profiles"] = limit
        self.save()
        return True

    def is_last_exit_clean(self):
        return self._data["last_exit_clean"]

    def set_last_exit_clean(self, flag):
        self._data["last_exit_clean"] = bool(flag)
        return self.save()

    def reset_to_default(self):
        self._data = self._default_data()
        return self.save()
