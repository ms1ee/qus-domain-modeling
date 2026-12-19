"""Configuration and persistent system state management."""
import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_data.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "last_unfinished_game_id": None,
}


class ConfigManager:
    """Stores display settings and the id of the last unfinished battle."""

    def __init__(self):
        self.config_path = DEFAULT_CONFIG_PATH
        self.db_path = DEFAULT_DB_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for key in DEFAULT_SETTINGS:
                    if key in data:
                        self.settings[key] = data[key]
        except (OSError, ValueError):
            pass
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_db_path(self):
        return self.db_path

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    def get_board_style(self):
        return self.settings.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def get_last_unfinished_game_id(self):
        return self.settings.get("last_unfinished_game_id")

    def set_last_unfinished_game_id(self, game_id):
        self.set("last_unfinished_game_id", game_id)

    def reset(self):
        """Revert all settings to their default state."""
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
