"""Persistent system configuration: board style and unfinished battle state."""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")
DEFAULT_EXPORT_PATH = os.path.join(DATA_DIR, "analysis_export.csv")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {
    "board_style": "standard",
    "unfinished_game": None,
}


class ConfigManager:
    """Stores system settings in a JSON file and keeps the unfinished battle marker."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for key in DEFAULT_SETTINGS:
            if key in data:
                self.settings[key] = data[key]
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self.settings, fh, ensure_ascii=False, indent=2)

    def get_board_style(self):
        return self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        self.save()
        return True

    def get_unfinished_game(self):
        info = self.settings.get("unfinished_game")
        return dict(info) if info else None

    def set_unfinished_game(self, game_type, game_id):
        self.settings["unfinished_game"] = {"game_type": game_type, "game_id": game_id}
        self.save()

    def clear_unfinished_game(self):
        self.settings["unfinished_game"] = None
        self.save()

    def reset_to_default(self):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.save()
