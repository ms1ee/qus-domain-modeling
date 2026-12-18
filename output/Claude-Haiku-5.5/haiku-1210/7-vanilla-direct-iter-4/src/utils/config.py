"""Configuration persistence (board style, unfinished battle pointer)."""
import copy
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")

BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "unfinished_battle": None,
}


class ConfigManager:
    """Stores system settings and the pointer to an unfinished battle in JSON."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        style = data.get("board_style")
        if style in BOARD_STYLES:
            self._settings["board_style"] = style
        pending = data.get("unfinished_battle")
        if isinstance(pending, dict):
            self._settings["unfinished_battle"] = pending
        else:
            self._settings["unfinished_battle"] = None
        return True

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            tmp_path = self.config_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.config_path)
            return True
        except OSError:
            return False

    def get_board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        return self.save()

    def get_unfinished_battle(self):
        pending = self._settings["unfinished_battle"]
        return dict(pending) if pending else None

    def set_unfinished_battle(self, info):
        self._settings["unfinished_battle"] = dict(info) if info else None
        return self.save()

    def reset_to_default(self):
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        return self.save()
