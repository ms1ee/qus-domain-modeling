"""Persistent system configuration management."""

import json
import os
from datetime import datetime

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
STORAGE_DIR = os.path.join(PROJECT_ROOT, "storage")
DEFAULT_CONFIG_PATH = os.path.join(STORAGE_DIR, "system_config.json")
DEFAULT_DB_PATH = os.path.join(STORAGE_DIR, "battle_records.db")

BOARD_STYLES = ("compact", "standard", "expanded")
MAX_PLAYER_PROFILES = 10


def _default_settings():
    return {
        "board_display_style": "standard",
        "max_player_profiles": MAX_PLAYER_PROFILES,
        "database_path": DEFAULT_DB_PATH,
        "last_exit_time": None,
    }


class ConfigManager:
    """Loads and stores system settings in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = _default_settings()
        self.load()

    def load(self):
        settings = _default_settings()
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    for key in settings:
                        if key in data:
                            settings[key] = data[key]
            except (OSError, ValueError):
                settings = _default_settings()
        if settings.get("board_display_style") not in BOARD_STYLES:
            settings["board_display_style"] = "standard"
        self._settings = settings
        return dict(settings)

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self._settings, fh, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value
        self.save()

    @property
    def board_display_style(self):
        return self._settings.get("board_display_style", "standard")

    def set_board_display_style(self, style):
        if style not in BOARD_STYLES:
            raise ValueError(f"未知的棋盘样式: {style}")
        self.set("board_display_style", style)

    @property
    def max_player_profiles(self):
        return MAX_PLAYER_PROFILES

    @property
    def database_path(self):
        return self._settings.get("database_path") or DEFAULT_DB_PATH

    @property
    def last_exit_time(self):
        value = self._settings.get("last_exit_time")
        if not value:
            return None
        try:
            return datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return None

    def set_last_exit_time(self, when):
        self.set("last_exit_time", when.isoformat(timespec="seconds"))

    def reset_to_defaults(self):
        self._settings = _default_settings()
        self.save()
