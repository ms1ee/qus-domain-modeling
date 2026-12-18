"""System configuration management (display style, last exit state)."""
import json
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
STORAGE_DIR = os.path.join(PROJECT_ROOT, "storage")
CONFIG_FILE = os.path.join(STORAGE_DIR, "config.json")
DB_FILE = os.path.join(STORAGE_DIR, "battle_records.db")

DISPLAY_STYLES = ("compact", "standard", "expanded")

DEFAULT_SETTINGS = {
    "board_display_style": "standard",
    "last_exit_state": "",
}


class ConfigManager:
    """Stores system settings in a JSON file under the storage directory."""

    def __init__(self):
        self._config_path = CONFIG_FILE
        self._settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        try:
            with open(self._config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            for key in DEFAULT_SETTINGS:
                if key in data:
                    self._settings[key] = data[key]
        if self._settings.get("board_display_style") not in DISPLAY_STYLES:
            self._settings["board_display_style"] = DEFAULT_SETTINGS["board_display_style"]
        if not isinstance(self._settings.get("last_exit_state"), str):
            self._settings["last_exit_state"] = ""

    def save(self):
        try:
            os.makedirs(STORAGE_DIR, exist_ok=True)
            with open(self._config_path, "w", encoding="utf-8") as fh:
                json.dump(self._settings, fh, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def get_db_path(self):
        return DB_FILE

    def get_display_style(self):
        return self._settings["board_display_style"]

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._settings["board_display_style"] = style
        return True

    def get_last_exit_state(self):
        return self._settings["last_exit_state"]

    def set_last_exit_state(self, state):
        self._settings["last_exit_state"] = state or ""

    def clear_last_exit_state(self):
        self._settings["last_exit_state"] = ""

    def reset_to_defaults(self):
        self._settings = dict(DEFAULT_SETTINGS)
