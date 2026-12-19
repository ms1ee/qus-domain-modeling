"""System configuration persistence (display style, unfinished battle pointer, paths)."""
import copy
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "game_data.db")
DISPLAY_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "display_style": "standard",
    "unfinished_game_id": None,
    "db_path": DEFAULT_DB_PATH,
}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings["display_style"] not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_SETTINGS["display_style"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._settings, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        if key not in DEFAULT_SETTINGS:
            raise KeyError(f"未知配置项: {key}")
        self._settings[key] = value
        self.save()

    def get_display_style(self):
        return self._settings["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            raise ValueError("显示风格必须是 compact / standard / expanded")
        self.set("display_style", style)

    def get_unfinished_game_id(self):
        return self._settings.get("unfinished_game_id")

    def set_unfinished_game_id(self, game_id):
        self.set("unfinished_game_id", game_id)

    def get_db_path(self):
        return self._settings.get("db_path") or DEFAULT_DB_PATH

    def reset_to_defaults(self):
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.save()
