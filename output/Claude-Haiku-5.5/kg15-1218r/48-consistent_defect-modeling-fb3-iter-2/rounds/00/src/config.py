"""Configuration management backed by an optional JSON file."""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "maze_size": [21, 21],
    "dfs_default_start": [0, 0],
    "prim_default_start": [1, 1],
    "default_algorithms": ["dfs", "bfs", "astar"],
    "default_iterations": 3,
    "random_seed": None,
}

_DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


class Config:
    """Holds project settings; values may be overridden by a JSON file.

    Attributes:
        settings (dict): effective settings.
        config_file_path (str): path of the JSON configuration file.
        last_error (str or None): last load/save error message.
    """

    def __init__(self, config_file_path=None):
        self.config_file_path = config_file_path or _DEFAULT_CONFIG_PATH
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.last_error = None
        self.load()

    def load(self):
        """Merge settings from the JSON file if it exists. Returns True on success."""
        self.last_error = None
        if not os.path.isfile(self.config_file_path):
            return False
        try:
            with open(self.config_file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                raise ValueError("configuration file must contain a JSON object")
            self.settings.update(data)
            return True
        except (OSError, ValueError) as exc:
            self.last_error = f"failed to load configuration: {exc}"
            return False

    def save(self):
        """Persist current settings to the JSON file. Returns True on success."""
        self.last_error = None
        try:
            directory = os.path.dirname(os.path.abspath(self.config_file_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_file_path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
            return True
        except (OSError, TypeError, ValueError) as exc:
            self.last_error = f"failed to save configuration: {exc}"
            return False

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
