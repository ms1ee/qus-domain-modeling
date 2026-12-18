"""System configuration persisted as JSON."""
import json
import os

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_CONFIG_PATH = os.path.join(_PROJECT_ROOT, "data", "config.json")


class ConfigManager:
    STYLES = ("compact", "standard", "expanded")
    DEFAULT_STYLE = "standard"

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = self._defaults()
        self.load()

    def _defaults(self):
        return {"board_style": self.DEFAULT_STYLE}

    def get_board_style(self):
        return self._settings["board_style"]

    def set_board_style(self, style):
        if style not in self.STYLES:
            return False
        self._settings["board_style"] = style
        return True

    def reset_to_default(self):
        self._settings = self._defaults()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict) and data.get("board_style") in self.STYLES:
            self._settings["board_style"] = data["board_style"]
        return True

    def save(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False
