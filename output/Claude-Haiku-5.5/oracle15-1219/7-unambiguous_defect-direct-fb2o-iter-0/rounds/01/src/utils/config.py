"""System configuration management (board display style and persistence)."""
import json
import os

DEFAULT_CONFIG_PATH = os.path.join("data", "config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_BOARD_STYLE = "standard"


class ConfigManager:
    """Stores user-adjustable settings in a small JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = {"board_style": DEFAULT_BOARD_STYLE}
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict) and data.get("board_style") in BOARD_STYLES:
            self._settings["board_style"] = data["board_style"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        try:
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def get_board_style(self):
        return self._settings.get("board_style", DEFAULT_BOARD_STYLE)

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        self._settings["board_style"] = style
        self.save()
        return True

    def reset_to_default(self):
        self._settings = {"board_style": DEFAULT_BOARD_STYLE}
        self.save()
