"""Persistent system configuration: board display style and unfinished battle state."""
import json
import os

PROJECT_ROOT = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "system_config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"


def _default_data():
    return {"board_style": DEFAULT_BOARD_STYLE, "unfinished_battle": None}


class ConfigManager:
    """Stores system settings and the pointer to the unfinished battle in a JSON file."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        self.config_path = config_path
        self._data = _default_data()
        self._load()

    def _load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(loaded, dict):
            return
        style = loaded.get("board_style")
        if style in BOARD_STYLES:
            self._data["board_style"] = style
        battle = loaded.get("unfinished_battle")
        if isinstance(battle, dict):
            self._data["unfinished_battle"] = battle

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        tmp_path = self.config_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self.config_path)

    def get_board_style(self):
        return self._data["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._data["board_style"] = style
        self.save()
        return True

    def get_unfinished_battle(self):
        battle = self._data["unfinished_battle"]
        return dict(battle) if battle else None

    def set_unfinished_battle(self, info):
        self._data["unfinished_battle"] = dict(info) if info else None

    def clear_all(self):
        self._data = _default_data()
        self.save()
