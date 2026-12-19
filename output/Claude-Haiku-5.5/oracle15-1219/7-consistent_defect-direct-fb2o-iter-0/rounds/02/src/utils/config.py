"""Configuration management: board display style, data paths and operation logs."""

from __future__ import annotations

import json
import os
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
VALID_BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
}


class ConfigManager:
    """Stores system settings in a JSON file inside the data directory."""

    def __init__(self, data_dir=None):
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.config_path = os.path.join(self.data_dir, "config.json")
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        self.settings = dict(DEFAULT_SETTINGS)
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self.settings[key] = data[key]
        if self.settings.get("board_style") not in VALID_BOARD_STYLES:
            self.settings["board_style"] = DEFAULT_SETTINGS["board_style"]

    def save(self):
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, indent=2)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    def get_board_style(self):
        return self.settings.get("board_style", DEFAULT_SETTINGS["board_style"])

    def set_board_style(self, style):
        if style not in VALID_BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        self.save()
        return True

    def reset(self):
        """Revert all settings to their default values."""
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()

    def get_db_path(self):
        return os.path.join(self.data_dir, "battle_data.db")

    def append_log(self, message):
        """Append a line to the operation log file. Failures are ignored."""
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            path = os.path.join(self.data_dir, "operations.log")
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(f"{stamp} {message}\n")
        except OSError:
            pass
