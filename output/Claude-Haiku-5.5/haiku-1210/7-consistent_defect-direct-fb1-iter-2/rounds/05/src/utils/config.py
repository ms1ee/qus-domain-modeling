"""System configuration and persisted lobby state (board style, unfinished battle)."""
import json
import os

DEFAULT_CONFIG_PATH = os.path.join(os.getcwd(), "board_game_config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_CONFIG = {
    "board_style": "standard",
    "unfinished_battle": None,
}


class ConfigManager:
    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for key in DEFAULT_CONFIG:
                    if key in data:
                        self._data[key] = data[key]
        except (OSError, ValueError):
            pass
        if self._data.get("board_style") not in BOARD_STYLES:
            self._data["board_style"] = DEFAULT_CONFIG["board_style"]
        return True

    def save(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_board_style(self):
        return self._data.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._data["board_style"] = style
        return True

    def get_unfinished_battle(self):
        return self._data.get("unfinished_battle")

    def set_unfinished_battle(self, record):
        self._data["unfinished_battle"] = record

    def reset_to_default(self):
        self._data = dict(DEFAULT_CONFIG)
        self.save()
        return True
