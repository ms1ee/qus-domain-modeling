"""System configuration and persisted runtime state."""
import json
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(ROOT_DIR, "data_store", "config.json")
BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "unfinished_game_id": None,
    "unfinished_game_type": None,
}


class ConfigManager:
    """Stores board display style and the pointer to the unfinished battle."""

    def __init__(self):
        self.config_path = DEFAULT_CONFIG_PATH
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for key in DEFAULT_SETTINGS:
            if key in data:
                self._settings[key] = data[key]
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get_board_style(self):
        return self._settings.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        self.save()
        return True

    def get_unfinished_game(self):
        game_id = self._settings.get("unfinished_game_id")
        if game_id is None:
            return None
        return game_id, self._settings.get("unfinished_game_type")

    def set_unfinished_game(self, game_id, game_type):
        self._settings["unfinished_game_id"] = game_id
        self._settings["unfinished_game_type"] = game_type
        self.save()

    def clear_unfinished_game(self):
        self._settings["unfinished_game_id"] = None
        self._settings["unfinished_game_type"] = None
        self.save()

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()
