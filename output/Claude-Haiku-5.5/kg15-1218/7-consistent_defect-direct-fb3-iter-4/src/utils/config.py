"""System configuration management."""
import json
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
DEFAULT_DB_PATH = os.path.join(STORAGE_DIR, "game_data.db")
DEFAULT_CONFIG_PATH = os.path.join(STORAGE_DIR, "config.json")
DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"display_style": "standard"}


class ConfigManager:
    """Loads, validates and persists system settings in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            style = data.get("display_style")
            if style in DISPLAY_STYLES:
                self.settings["display_style"] = style
        return True

    def save(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.config_path)), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get_display_style(self):
        return self.settings.get("display_style", "standard")

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.settings["display_style"] = style
        return self.save()

    def reset_to_defaults(self):
        self.settings = dict(DEFAULT_SETTINGS)
        return self.save()
