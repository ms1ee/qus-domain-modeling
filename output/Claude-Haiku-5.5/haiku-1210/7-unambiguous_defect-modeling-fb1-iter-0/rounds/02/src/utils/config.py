"""System configuration persisted as a small JSON file."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 20


class ConfigManager:
    """Stores display style, player profile limit and last exit state."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = self._defaults()
        self._load()

    @staticmethod
    def _defaults():
        return {
            "display_style": DEFAULT_DISPLAY_STYLE,
            "max_player_profiles": DEFAULT_MAX_PLAYER_PROFILES,
            "last_exit_state": "",
        }

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(loaded, dict):
            return
        for key in self._data:
            if key in loaded:
                self._data[key] = loaded[key]
        if self._data["display_style"] not in DISPLAY_STYLES:
            self._data["display_style"] = DEFAULT_DISPLAY_STYLE
        if not isinstance(self._data["max_player_profiles"], int) or self._data["max_player_profiles"] < 1:
            self._data["max_player_profiles"] = DEFAULT_MAX_PLAYER_PROFILES
        if not isinstance(self._data["last_exit_state"], str):
            self._data["last_exit_state"] = ""

    def _save(self):
        directory = os.path.dirname(self.config_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)

    def get_display_style(self):
        return self._data["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._data["display_style"] = style
        self._save()
        return True

    def get_max_player_profiles(self):
        return self._data["max_player_profiles"]

    def get_last_exit_state(self):
        return self._data["last_exit_state"]

    def set_last_exit_state(self, state):
        self._data["last_exit_state"] = "" if state is None else str(state)
        self._save()

    def reset(self):
        """Restore default configuration values."""
        self._data = self._defaults()
        self._save()
