"""Configuration management backed by an optional JSON file."""

import copy
import json
import os

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(_MODULE_DIR, "config.json")

DEFAULT_SETTINGS = {
    "data_directory": os.path.join(_MODULE_DIR, "..", "data"),
    "default_maze_size": [21, 21],
    "default_generation_algorithm": "dfs",
    "default_solver_algorithm": "astar",
    "performance_iterations": 3,
    "random_seed": None,
}


class Config:
    """Loads, stores and saves program settings.

    Settings missing from the JSON file fall back to DEFAULT_SETTINGS.
    """

    def __init__(self, config_path=None):
        if config_path is not None and not isinstance(config_path, str):
            raise TypeError("config_path must be a string or None")
        self.config_path = os.path.abspath(config_path or DEFAULT_CONFIG_PATH)
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.last_error = None
        self.load()

    def load(self):
        """Load settings from the JSON file. Returns True on success.

        If the file is missing or invalid, default settings are kept and
        the reason is stored in ``last_error``.
        """
        if not os.path.isfile(self.config_path):
            self.last_error = None
            return False
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self.last_error = f"Failed to read config file: {exc}"
            return False
        if not isinstance(data, dict):
            self.last_error = "Config file must contain a JSON object."
            return False
        self.settings.update(data)
        self.last_error = None
        return True

    def save(self):
        """Write current settings to the JSON file. Returns True on success."""
        try:
            directory = os.path.dirname(self.config_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError) as exc:
            self.last_error = f"Failed to write config file: {exc}"
            return False
        return True

    def get(self, key, default=None):
        """Return the value of a setting, or ``default`` if absent."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set the value of a setting."""
        if not isinstance(key, str):
            raise TypeError("Setting key must be a string")
        self.settings[key] = value
