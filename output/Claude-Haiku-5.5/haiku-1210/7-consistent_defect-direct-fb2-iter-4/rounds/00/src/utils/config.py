"""System configuration: board display style and persisted settings."""

import copy
import json
import os

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
DEFAULT_DB_PATH = os.path.join(STORAGE_DIR, "battle_records.db")
DEFAULT_CONFIG_PATH = os.path.join(STORAGE_DIR, "config.json")
DEFAULT_EXPORT_PATH = os.path.join(STORAGE_DIR, "analysis_report.csv")

BOARD_STYLES = ("compact", "standard", "expanded")
DEFAULT_SETTINGS = {"board_style": "standard"}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        """Load settings from disk. Missing or broken files keep defaults."""
        if not os.path.exists(self.config_path):
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]
        return True

    def save(self):
        """Persist settings to disk. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            return False
        return True

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        return self.save()

    def get_board_style(self):
        style = self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])
        return style if style in BOARD_STYLES else DEFAULT_SETTINGS["board_style"]

    def set_board_style(self, style):
        if style not in BOARD_STYLES:
            return False
        return self.set("board_style", style)

    def reset_to_defaults(self):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        return self.save()
