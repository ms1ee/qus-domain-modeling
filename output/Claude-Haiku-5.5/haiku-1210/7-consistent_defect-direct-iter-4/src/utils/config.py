"""Configuration management and persistent session state."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_data.db")

DISPLAY_STYLES = ("compact", "standard", "expanded")
SESSION_CLEAN = "clean"
SESSION_RUNNING = "running"

DEFAULT_SETTINGS = {
    "display_style": "standard",
    "session_state": SESSION_CLEAN,
}


class ConfigManager:
    """Stores display preferences and the session state flag in a JSON file."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._settings = dict(DEFAULT_SETTINGS)
        self._load()

    def _load(self):
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        for key in DEFAULT_SETTINGS:
            if key in data:
                self._settings[key] = data[key]
        if self._settings["display_style"] not in DISPLAY_STYLES:
            self._settings["display_style"] = DEFAULT_SETTINGS["display_style"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        try:
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get_display_style(self):
        return self._settings.get("display_style", "standard")

    def set_display_style(self, style):
        if style not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        self.save()
        return True

    def get_db_path(self):
        return DEFAULT_DB_PATH

    def get_session_state(self):
        return self._settings.get("session_state", SESSION_CLEAN)

    def set_session_state(self, state):
        self._settings["session_state"] = state
        self.save()

    def reset_to_defaults(self):
        session = self.get_session_state()
        self._settings = dict(DEFAULT_SETTINGS)
        self._settings["session_state"] = session
        self.save()
