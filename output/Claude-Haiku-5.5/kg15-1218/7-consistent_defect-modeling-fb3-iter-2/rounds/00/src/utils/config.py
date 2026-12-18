"""System configuration management (display style, profile limit, lobby state)."""
import json
import os

DEFAULT_DATA_DIR = "boardgame_data"
DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "展开"}
DEFAULT_MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Loads and stores system settings in a JSON file inside the data directory."""

    def __init__(self):
        self.data_dir = os.environ.get("BOARDGAME_DATA_DIR", DEFAULT_DATA_DIR)
        os.makedirs(self.data_dir, exist_ok=True)
        self.config_path = os.path.join(self.data_dir, "system_config.json")
        self._config = self._defaults()
        self._load()

    @staticmethod
    def _defaults():
        return {
            "board_display_style": "standard",
            "max_player_profiles": DEFAULT_MAX_PLAYER_PROFILES,
            "last_exit_time": None,
        }

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(stored, dict):
            return
        style = stored.get("board_display_style")
        if style in DISPLAY_STYLES:
            self._config["board_display_style"] = style
        profiles = stored.get("max_player_profiles")
        if isinstance(profiles, int) and profiles > 0:
            self._config["max_player_profiles"] = profiles
        last_exit = stored.get("last_exit_time")
        if last_exit is None or isinstance(last_exit, (int, float)):
            self._config["last_exit_time"] = last_exit

    @property
    def board_display_style(self):
        return self._config["board_display_style"]

    @property
    def max_player_profiles(self):
        return self._config["max_player_profiles"]

    @property
    def last_exit_time(self):
        return self._config["last_exit_time"]

    @property
    def db_path(self):
        return os.path.join(self.data_dir, "battles.db")

    def set_board_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._config["board_display_style"] = style
        return True

    def set_last_exit_time(self, timestamp):
        self._config["last_exit_time"] = timestamp

    def reset_to_defaults(self):
        self._config = self._defaults()

    def save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._config, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False
