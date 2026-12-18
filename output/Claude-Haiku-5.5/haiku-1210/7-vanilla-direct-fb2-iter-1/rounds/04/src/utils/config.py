"""System configuration persistence (board display style etc.)."""
import json
import os

CONFIG_PATH = os.path.join("data", "config.json")
BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Holds system settings and persists them to a JSON file."""

    def __init__(self):
        self.config_path = CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from file. Returns True when the file was read."""
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict) and data.get("board_style") in BOARD_STYLES:
            self.settings["board_style"] = data["board_style"]
        return True

    def save(self):
        """Persist settings. Returns True on success."""
        try:
            folder = os.path.dirname(self.config_path) or "."
            os.makedirs(folder, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_board_style(self):
        return self.settings["board_style"]

    def set_board_style(self, style):
        """Set display style ('compact', 'standard', 'expanded'). Returns success."""
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        self.save()
        return True

    def reset_to_default(self):
        """Revert all settings to defaults."""
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
