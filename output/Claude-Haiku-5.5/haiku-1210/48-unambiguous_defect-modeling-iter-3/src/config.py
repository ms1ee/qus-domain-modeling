"""Configuration management backed by a JSON file."""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_size": 10,
    "default_algorithm": "dfs",
    "default_start_point": [0, 0],
    "default_iterations": 3,
    "compare_algorithms": ["dfs", "bfs", "astar"],
    "save_format": "npy",
    "random_seed": None,
}


class Config:
    """Settings container.

    Attributes:
        settings: dict of configuration values.
        config_file_path: JSON file used for loading and saving.
        load_error: last loading error message, or None.
    """

    def __init__(self, config_file_path=None):
        self.config_file_path = config_file_path
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load_error = None
        if config_file_path and os.path.isfile(config_file_path):
            self.load(config_file_path)

    def load(self, path=None):
        """Load settings from a JSON file. Returns True on success."""
        path = path or self.config_file_path
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                raise ValueError("configuration file must contain a JSON object")
            self.settings.update(data)
            self.load_error = None
            return True
        except (OSError, TypeError, ValueError) as exc:
            self.load_error = str(exc)
            return False

    def save(self, path=None):
        """Save settings to a JSON file. Returns True on success."""
        path = path or self.config_file_path
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
            return True
        except (OSError, TypeError, ValueError) as exc:
            self.load_error = str(exc)
            return False

    def get(self, key, default=None):
        """Return a setting value or default."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value
