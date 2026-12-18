"""System configuration persistence (display style, unfinished battle state)."""
import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data_store")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_data.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_NAMES = {
    "compact": "紧凑模式",
    "standard": "标准模式",
    "expanded": "扩展模式",
}

DEFAULT_SETTINGS = {
    "display_style": "standard",
    "unfinished_game": None,
}


class ConfigManager:
    """Loads and saves system settings as a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings["display_style"] not in DISPLAY_STYLES:
            self._settings["display_style"] = "standard"

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        return self.save()

    def get_display_style(self):
        return self._settings.get("display_style", "standard")

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        return self.set("display_style", style)

    def save_unfinished_game(self, game_id, game_type):
        """Persist the id of the battle that was suspended or interrupted."""
        return self.set("unfinished_game", {"game_id": game_id, "game_type": game_type})

    def get_unfinished_game(self):
        return self._settings.get("unfinished_game")

    def clear_unfinished_game(self, game_id=None):
        pending = self._settings.get("unfinished_game")
        if pending is None:
            return
        if game_id is None or pending.get("game_id") == game_id:
            self.set("unfinished_game", None)

    def reset_to_defaults(self):
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        return self.save()
