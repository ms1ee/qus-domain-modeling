"""System configuration management (display style, persistence, reset)."""
import json
import os

DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "battle_records.db")
DEFAULT_CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

DISPLAY_STYLES = ("compact", "standard", "expanded")

_DEFAULTS = {
    "display_style": "standard",
    "last_exit_time": None,
}


class ConfigManager:
    """Holds system settings. Nothing is read from or written to disk
    unless load() or save() is called explicitly."""

    def __init__(self):
        self._settings = dict(_DEFAULTS)

    # ----- display style -----
    def get_display_style(self):
        return self._settings.get("display_style", "standard")

    def set_display_style(self, style):
        """Set the board display style. Returns False for unknown styles."""
        if style not in DISPLAY_STYLES:
            return False
        self._settings["display_style"] = style
        return True

    # ----- generic access -----
    def get(self, key, default=None):
        return self._settings.get(key, default)

    def set(self, key, value):
        self._settings[key] = value

    # ----- session state -----
    def set_last_exit_time(self, timestamp):
        self._settings["last_exit_time"] = int(timestamp)

    def get_last_exit_time(self):
        return self._settings.get("last_exit_time")

    # ----- reset -----
    def reset_to_defaults(self):
        self._settings = dict(_DEFAULTS)

    def to_dict(self):
        return dict(self._settings)

    # ----- persistence -----
    def load(self, path=DEFAULT_CONFIG_PATH):
        """Load settings from a JSON file. Returns True on success."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        for key in _DEFAULTS:
            if key in data:
                self._settings[key] = data[key]
        if self._settings.get("display_style") not in DISPLAY_STYLES:
            self._settings["display_style"] = "standard"
        return True

    def save(self, path=DEFAULT_CONFIG_PATH):
        """Save settings to a JSON file. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self._settings, handle, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False
