"""Configuration management and persistent system state."""
import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "max_players": 100,
    "last_unfinished_game_id": None,
}


class ConfigManager:
    """Stores system settings and the last unfinished battle in a JSON file."""

    def __init__(self, config_path=None):
        self.data_dir = DATA_DIR
        self.config_path = config_path or os.path.join(DATA_DIR, "config.json")
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk. Returns True when a file was read."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings["board_style"] not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        return self.save()

    @property
    def board_style(self):
        return self._settings.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        return self.set("board_style", style)

    @property
    def max_players(self):
        return int(self._settings.get("max_players", 100))

    @property
    def last_unfinished_game_id(self):
        return self._settings.get("last_unfinished_game_id")

    def set_unfinished_game(self, game_id):
        return self.set("last_unfinished_game_id", game_id)

    def get_db_path(self):
        return os.path.join(self.data_dir, "games.db")

    def reset_to_defaults(self):
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        return self.save()
