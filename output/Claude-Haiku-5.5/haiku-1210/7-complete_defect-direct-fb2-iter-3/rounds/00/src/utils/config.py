"""System configuration management (board style, database location)."""
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "game.db")
BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_CONFIG = {
    "board_style": "standard",
    "db_path": DEFAULT_DB_PATH,
}


class ConfigManager:
    """Loads and persists system configuration as a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._config = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        data = {}
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
                if isinstance(loaded, dict):
                    data = loaded
            except (OSError, ValueError):
                data = {}
        config = dict(DEFAULT_CONFIG)
        config.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
        if config["board_style"] not in BOARD_STYLES:
            config["board_style"] = DEFAULT_CONFIG["board_style"]
        if not isinstance(config["db_path"], str) or not config["db_path"]:
            config["db_path"] = DEFAULT_DB_PATH
        self._config = config

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self._config, fh, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._config.get(key, default)

    def set(self, key, value):
        self._config[key] = value
        self.save()

    def get_board_style(self):
        return self._config.get("board_style", DEFAULT_CONFIG["board_style"])

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._config["board_style"] = style
        self.save()
        return True

    def get_db_path(self):
        return self._config.get("db_path", DEFAULT_DB_PATH)

    def reset_to_default(self):
        self._config = dict(DEFAULT_CONFIG)
        self.save()
