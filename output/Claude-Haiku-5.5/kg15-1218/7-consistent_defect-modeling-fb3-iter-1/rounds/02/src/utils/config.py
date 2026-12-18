"""Persistent system configuration: display style, exit state and storage paths."""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data_store")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battles.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "system_config.json")

DISPLAY_STYLES = ("compact", "standard", "expanded")
MAX_PLAYER_PROFILES = 10

DEFAULT_SETTINGS = {
    "display_style": "standard",
    "max_player_profiles": MAX_PLAYER_PROFILES,
    "database_path": DEFAULT_DB_PATH,
    "clean_exit": True,
    "last_exit_time": None,
    "unfinished_battle_ids": [],
}


class ConfigManager:
    """Loads and saves system settings as a JSON document."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(data, dict):
            for key, value in data.items():
                if key in DEFAULT_SETTINGS:
                    self._settings[key] = value
        if self._settings.get("display_style") not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_SETTINGS["display_style"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._settings, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        self.save()

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self.set("display_style", style)
        return True

    def reset(self):
        self._settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.save()
