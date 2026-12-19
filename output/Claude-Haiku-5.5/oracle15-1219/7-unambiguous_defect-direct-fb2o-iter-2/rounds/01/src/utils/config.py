"""System configuration management (board style, player limit, database path)."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "max_players": 100,
    "db_path": os.path.join(DATA_DIR, "battle_records.db"),
}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
    MIN_PLAYERS = 2
    MAX_PLAYERS_LIMIT = 1000

    def __init__(self, config_path=None):
        self.config_path = config_path or self.DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self.settings["board_style"] = style
        max_players = data.get("max_players")
        if isinstance(max_players, int) and self.MIN_PLAYERS <= max_players <= self.MAX_PLAYERS_LIMIT:
            self.settings["max_players"] = max_players
        db_path = data.get("db_path")
        if isinstance(db_path, str) and db_path.strip():
            self.settings["db_path"] = db_path.strip()

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def get_board_style(self):
        return self.settings["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        self.save()
        return True

    def get_max_players(self):
        return self.settings["max_players"]

    def get_db_path(self):
        return self.settings["db_path"]

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
