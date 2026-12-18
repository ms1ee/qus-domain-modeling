"""System configuration persistence: board display style, exit state and storage paths."""

import json
import os
import time

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
BOARD_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_style": "standard",
    "last_exit_time": None,
}


class ConfigManager:
    """Loads and stores system settings as JSON inside the data directory."""

    CONFIG_FILE = "config.json"
    DB_FILE = "battle.db"

    def __init__(self, data_dir=None):
        self.data_dir = os.path.abspath(data_dir or DEFAULT_DATA_DIR)
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    @property
    def config_path(self):
        return os.path.join(self.data_dir, self.CONFIG_FILE)

    @property
    def db_path(self):
        return os.path.join(self.data_dir, self.DB_FILE)

    def load(self):
        """Load settings from disk; missing or corrupt files fall back to defaults."""
        self.settings = dict(DEFAULT_SETTINGS)
        if not os.path.isfile(self.config_path):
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
        if self.settings.get("board_style") not in BOARD_STYLES:
            self.settings["board_style"] = "standard"

    def save(self):
        os.makedirs(self.data_dir, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value

    def get_board_style(self):
        style = self.settings.get("board_style", "standard")
        return style if style in BOARD_STYLES else "standard"

    def set_board_style(self, style):
        """Switch board display style; returns False for unsupported styles."""
        if style not in BOARD_STYLES:
            return False
        self.settings["board_style"] = style
        self.save()
        return True

    def mark_exit(self):
        """Record the time of the last normal exit."""
        self.settings["last_exit_time"] = time.time()

    def reset_to_default(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.save()
