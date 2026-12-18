"""System configuration and storage path definitions."""

import json
import os


BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORAGE_DIR = os.path.join(BASE_DIR, "storage")
DB_PATH = os.path.join(STORAGE_DIR, "battle.db")
CONFIG_PATH = os.path.join(STORAGE_DIR, "config.json")
ANALYSIS_EXPORT_PATH = os.path.join(STORAGE_DIR, "analysis_export.csv")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DISPLAY_STYLE_LABELS = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}

DEFAULT_SETTINGS = {
    "display_style": "standard",
    "last_exit_time": None,
}


class ConfigManager:
    """Loads, validates and persists system settings in a JSON file."""

    def __init__(self):
        self.config_path = CONFIG_PATH
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}

        settings = dict(DEFAULT_SETTINGS)
        for key in DEFAULT_SETTINGS:
            if key in data:
                settings[key] = data[key]
        if settings["display_style"] not in DISPLAY_STYLES:
            settings["display_style"] = DEFAULT_SETTINGS["display_style"]
        self.settings = settings
        return self.settings

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, ensure_ascii=False, indent=2)

    def get_display_style(self):
        return self.settings.get("display_style", DEFAULT_SETTINGS["display_style"])

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.settings["display_style"] = style
        self.save()
        return True

    def get_last_exit_time(self):
        return self.settings.get("last_exit_time")

    def set_last_exit_time(self, timestamp):
        self.settings["last_exit_time"] = timestamp
        self.save()

    def reset(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
        return self.settings
