"""System configuration management."""
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "data", "config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
BOARD_STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Stores display settings in a JSON file and provides defaults."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key, value in data.items():
                if key in DEFAULT_SETTINGS:
                    self._settings[key] = value
        if self._settings.get("board_style") not in BOARD_STYLES:
            self._settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self):
        try:
            directory = os.path.dirname(self.config_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def get_board_style(self):
        return self._settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        self.save()
        return True

    def reset(self):
        self._settings = dict(DEFAULT_SETTINGS)
        self.save()
