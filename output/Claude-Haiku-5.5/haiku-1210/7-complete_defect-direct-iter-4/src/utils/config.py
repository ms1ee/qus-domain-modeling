"""System configuration management."""
import json
import os

DISPLAY_MODES = ("compact", "standard", "expanded")
DEFAULT_CONFIG = {"display_mode": "standard"}


def default_config_path():
    """Return the default location of the configuration file."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(root, "data", "system_config.json")


class ConfigManager:
    """Loads, stores and resets system settings."""

    def __init__(self, config_path=None):
        self.config_path = config_path or default_config_path()
        self._data = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        loaded = {}
        if os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
            except (OSError, ValueError):
                loaded = {}
        if not isinstance(loaded, dict):
            loaded = {}
        self._data = dict(DEFAULT_CONFIG)
        self._data.update(loaded)
        if self._data.get("display_mode") not in DISPLAY_MODES:
            self._data["display_mode"] = DEFAULT_CONFIG["display_mode"]

    def save(self):
        directory = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value

    @property
    def display_mode(self):
        return self._data.get("display_mode", DEFAULT_CONFIG["display_mode"])

    def set_display_mode(self, mode):
        if mode not in DISPLAY_MODES:
            return False
        self._data["display_mode"] = mode
        self.save()
        return True

    def reset(self):
        self._data = dict(DEFAULT_CONFIG)
        self.save()
