"""Persistent system configuration management."""
from __future__ import annotations

import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")

DISPLAY_STYLES = ("compact", "standard", "expanded")

DEFAULT_CONFIG = {
    "display_style": "standard",
    "max_player_profiles": 10,
    "db_path": os.path.join(DATA_DIR, "battle_records.db"),
    "export_dir": os.path.join(DATA_DIR, "exports"),
}


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self):
        self.config_path = CONFIG_FILE
        self._config = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in DEFAULT_CONFIG:
                    if key in data:
                        self._config[key] = data[key]
        except (OSError, ValueError):
            pass
        if self._config.get("display_style") not in DISPLAY_STYLES:
            self._config["display_style"] = DEFAULT_CONFIG["display_style"]
        try:
            self._config["max_player_profiles"] = int(self._config["max_player_profiles"])
        except (TypeError, ValueError):
            self._config["max_player_profiles"] = DEFAULT_CONFIG["max_player_profiles"]

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._config, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get_display_style(self):
        return self._config["display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._config["display_style"] = style
        self.save()
        return True

    def get_max_player_profiles(self):
        return self._config["max_player_profiles"]

    def get_db_path(self):
        return self._config["db_path"]

    def get_export_dir(self):
        return self._config["export_dir"]

    def reset_to_default(self):
        self._config = dict(DEFAULT_CONFIG)
        self.save()
