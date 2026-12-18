"""System configuration and persisted system state (JSON file)."""
import json
import os
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data_store")
DEFAULT_DB_PATH = os.path.join(DEFAULT_DATA_DIR, "battles.db")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_DATA_DIR, "system_config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class ConfigManager:
    DEFAULT_MAX_PLAYER_PROFILES = 10

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.board_display_style = "standard"
        self.max_player_profiles = self.DEFAULT_MAX_PLAYER_PROFILES
        self.database_path = DEFAULT_DB_PATH
        self.last_exit_time = None
        self.unfinished_battle_id = None
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        style = data.get("board_display_style")
        if style in DISPLAY_STYLES:
            self.board_display_style = style
        max_profiles = data.get("max_player_profiles")
        if isinstance(max_profiles, int) and max_profiles > 0:
            self.max_player_profiles = max_profiles
        database_path = data.get("database_path")
        if isinstance(database_path, str) and database_path:
            self.database_path = database_path
        last_exit = data.get("last_exit_time")
        if isinstance(last_exit, (int, float)):
            self.last_exit_time = float(last_exit)
        unfinished = data.get("unfinished_battle_id")
        self.unfinished_battle_id = str(unfinished) if unfinished is not None else None

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        data = {
            "board_display_style": self.board_display_style,
            "max_player_profiles": self.max_player_profiles,
            "database_path": self.database_path,
            "last_exit_time": self.last_exit_time,
            "unfinished_battle_id": self.unfinished_battle_id,
        }
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.board_display_style = style
        self.save()
        return True

    def set_unfinished_battle(self, battle_id):
        self.unfinished_battle_id = None if battle_id is None else str(battle_id)
        self.save()

    def clear_unfinished_battle(self):
        if self.unfinished_battle_id is None:
            return
        self.unfinished_battle_id = None
        self.save()

    def record_exit(self):
        self.last_exit_time = time.time()
        self.save()

    def reset_to_defaults(self):
        self.board_display_style = "standard"
        self.max_player_profiles = self.DEFAULT_MAX_PLAYER_PROFILES
        self.database_path = DEFAULT_DB_PATH
        self.last_exit_time = None
        self.unfinished_battle_id = None
        self.save()
