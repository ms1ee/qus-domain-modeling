"""System configuration management (display style, database path, recovery marker)."""

import json
import os

DISPLAY_STYLES = ("COMPACT", "STANDARD", "EXPANDED")

_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROJECT_DIR = os.path.dirname(_SRC_DIR)
DEFAULT_DATA_DIR = os.path.join(_PROJECT_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DEFAULT_DATA_DIR, "battle_records.db")
DEFAULT_CONFIG_PATH = os.path.join(DEFAULT_DATA_DIR, "config.json")


class ConfigManager:
    """Loads and stores system settings as a JSON file.

    Constructing the manager only reads the configuration file; changes are
    written to disk only when save() is called.
    """

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._data = self._default_data()
        self.load()

    @staticmethod
    def _default_data():
        return {
            "default_display_style": "STANDARD",
            "db_path": DEFAULT_DB_PATH,
            "last_exit_battle_id": None,
        }

    def load(self):
        """Load settings from disk, keeping defaults for missing or invalid values."""
        if not os.path.isfile(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(stored, dict):
            return
        for key in self._data:
            if key in stored:
                self._data[key] = stored[key]
        if str(self._data["default_display_style"]).upper() not in DISPLAY_STYLES:
            self._data["default_display_style"] = "STANDARD"

    def save(self):
        """Persist settings to the configuration file."""
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2)

    def reset(self):
        """Restore default values in memory (call save() to persist)."""
        self._data = self._default_data()

    @property
    def display_style(self):
        return str(self._data["default_display_style"]).upper()

    def set_display_style(self, style):
        value = str(style).upper()
        if value not in DISPLAY_STYLES:
            raise ValueError("未知的显示风格: %s" % style)
        self._data["default_display_style"] = value

    @property
    def db_path(self):
        return self._data["db_path"]

    def set_db_path(self, path):
        self._data["db_path"] = str(path)

    @property
    def last_exit_battle_id(self):
        value = self._data["last_exit_battle_id"]
        return None if value is None else str(value)

    def set_last_exit_battle_id(self, battle_id):
        self._data["last_exit_battle_id"] = None if battle_id is None else str(battle_id)
