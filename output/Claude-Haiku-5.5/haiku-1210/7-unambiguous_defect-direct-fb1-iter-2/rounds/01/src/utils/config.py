"""System configuration persistence (board style, exit state, defaults)."""
import copy
import json
import os
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DB_PATH = os.path.join(DEFAULT_DATA_DIR, "battle_data.db")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_DATA_DIR, "system_config.json")

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_CONFIG = {
    "board_style": "standard",
    "last_exit_time": None,
    "unfinished_game_ids": [],
}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._config = copy.deepcopy(DEFAULT_CONFIG)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                if key in data:
                    self._config[key] = data[key]
        if self._config.get("board_style") not in BOARD_STYLES:
            self._config["board_style"] = DEFAULT_CONFIG["board_style"]

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._config, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return copy.deepcopy(self._config.get(key, default))

    def set(self, key, value):
        self._config[key] = value
        return self.save()

    def get_board_style(self):
        return self._config["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            raise ValueError(f"Unknown board style: {style}")
        self._config["board_style"] = style
        return self.save()

    def record_exit(self, unfinished_game_ids):
        """Record the state at system exit (time and unfinished battles)."""
        self._config["last_exit_time"] = int(time.time())
        self._config["unfinished_game_ids"] = list(unfinished_game_ids)
        return self.save()

    def reset_to_default(self):
        self._config = copy.deepcopy(DEFAULT_CONFIG)
        return self.save()
