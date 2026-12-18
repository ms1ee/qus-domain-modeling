"""System configuration management with JSON persistence."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data_store")
DEFAULT_DB_FILE = os.path.join(DATA_DIR, "battle_records.db")
DEFAULT_CONFIG_FILE = os.path.join(DATA_DIR, "config.json")

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "max_player_profiles": 10,
    "board_style": "standard",
    "language": "zh-CN",
    "flush_interval": 5,
    "last_battle_id": None,
}


class ConfigManager:
    """Loads, stores and resets system settings."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_FILE
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = "standard"

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self.settings, fh, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    @property
    def board_style(self):
        return self.settings.get("board_style", "standard")

    @property
    def max_player_profiles(self):
        return int(self.settings.get("max_player_profiles", 10))

    @property
    def flush_interval(self):
        return int(self.settings.get("flush_interval", 5))

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.set("board_style", style)
        return True

    def reset_to_default(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()

    @staticmethod
    def get_db_path():
        return DEFAULT_DB_FILE
