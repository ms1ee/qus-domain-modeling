"""Configuration management: board display style, unfinished battle state and persistence."""
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

BOARD_STYLES = ("compact", "standard", "expanded")
BOARD_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}

DEFAULT_CONFIG = {
    "board_style": "standard",
    "unfinished_game": None,
}


class ConfigManager:
    """Loads and stores system settings as a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.data = self._load()

    def _load(self):
        config = dict(DEFAULT_CONFIG)
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                config.update(loaded)
        except (OSError, ValueError):
            pass
        if config.get("board_style") not in BOARD_STYLES:
            config["board_style"] = "standard"
        if not isinstance(config.get("unfinished_game"), (dict, type(None))):
            config["unfinished_game"] = None
        return config

    def save(self):
        """Persist configuration atomically. Returns True on success."""
        try:
            directory = os.path.dirname(self.config_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            tmp_path = self.config_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.config_path)
            return True
        except OSError:
            return False

    def get_board_style(self):
        return self.data.get("board_style", "standard")

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self.data["board_style"] = style
        return self.save()

    def get_unfinished_game(self):
        info = self.data.get("unfinished_game")
        return dict(info) if info else None

    def set_unfinished_game(self, info):
        self.data["unfinished_game"] = dict(info) if info else None
        return self.save()

    def clear_unfinished_game(self):
        return self.set_unfinished_game(None)

    def reset(self):
        """Restore default settings."""
        self.data = dict(DEFAULT_CONFIG)
        return self.save()
