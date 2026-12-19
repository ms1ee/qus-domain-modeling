"""System configuration persistence: display style, profile limit and exit time."""

import json
import os
import time

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_FILE = os.path.join(DATA_DIR, "system_config.json")
DATABASE_FILE = os.path.join(DATA_DIR, "battle_records.db")
ANALYSIS_EXPORT_FILE = os.path.join(DATA_DIR, "analysis_export.csv")

DISPLAY_STYLES = ("compact", "standard", "expanded")
DEFAULT_DISPLAY_STYLE = "standard"
DEFAULT_MAX_PLAYER_PROFILES = 10


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self):
        self.config_path = CONFIG_FILE
        self._settings = self._default_settings()
        self._load()

    @staticmethod
    def _default_settings():
        return {
            "display_style": DEFAULT_DISPLAY_STYLE,
            "max_player_profiles": DEFAULT_MAX_PLAYER_PROFILES,
            "last_exit_time": None,
        }

    def _load(self):
        if not os.path.isfile(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for key in self._settings:
            if key in data:
                self._settings[key] = data[key]
        if self._settings["display_style"] not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_DISPLAY_STYLE
        limit = self._settings["max_player_profiles"]
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            self._settings["max_player_profiles"] = DEFAULT_MAX_PLAYER_PROFILES

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_display_style(self):
        return self._settings["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        return self.save()

    def get_max_player_profiles(self):
        return self._settings["max_player_profiles"]

    def get_last_exit_time(self):
        return self._settings["last_exit_time"]

    def record_exit(self, timestamp=None):
        self._settings["last_exit_time"] = time.time() if timestamp is None else timestamp
        return self.save()

    def reset_to_defaults(self):
        self._settings = self._default_settings()
        return self.save()
