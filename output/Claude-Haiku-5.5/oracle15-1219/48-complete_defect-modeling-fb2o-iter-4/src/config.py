"""Configuration management for the maze project.

Configuration values are kept in memory and can be loaded from or saved to a
JSON file. Missing or malformed configuration files never crash the program;
the failure is recorded in ``Config.last_error`` and the defaults are kept.
"""

import copy
import json
import os

DEFAULT_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "default_maze_size": 21,
    "default_generator": "dfs",
    "default_solver": "astar",
    "default_iterations": 3,
    "random_seed": None,
}


class Config:
    """Holds project configuration values with JSON persistence."""

    def __init__(self, config_file=None):
        self.config_file = config_file if config_file is not None else DEFAULT_CONFIG_FILE
        self._data = copy.deepcopy(DEFAULT_CONFIG)
        self.last_error = None

    @property
    def default_start_point(self):
        """Return the default start point as a [row, column] list."""
        return list(self._data["default_start_point"])

    def get(self, key, default=None):
        """Return a configuration value or ``default`` if the key is unknown."""
        return copy.deepcopy(self._data.get(key, default))

    def set(self, key, value):
        """Set a configuration value after basic validation."""
        if key == "default_start_point":
            if (not isinstance(value, (list, tuple)) or len(value) != 2
                    or not all(isinstance(v, int) and not isinstance(v, bool) for v in value)):
                raise ValueError("default_start_point must be a [row, column] pair of integers")
            value = [int(value[0]), int(value[1])]
        self._data[key] = copy.deepcopy(value)

    def as_dict(self):
        """Return a copy of all configuration values."""
        return copy.deepcopy(self._data)

    def load(self, path=None):
        """Load configuration from a JSON file. Returns True on success."""
        path = path if path is not None else self.config_file
        self.last_error = None
        if not os.path.isfile(path):
            self.last_error = f"configuration file not found: {path}"
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if not isinstance(loaded, dict):
                raise ValueError("configuration root must be a JSON object")
            for key, value in loaded.items():
                if key in DEFAULT_CONFIG:
                    self.set(key, value)
            return True
        except (OSError, ValueError, TypeError) as exc:
            self.last_error = f"failed to load configuration: {exc}"
            return False

    def save(self, path=None):
        """Save configuration to a JSON file. Returns True on success."""
        path = path if path is not None else self.config_file
        self.last_error = None
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self._data, handle, indent=2)
            return True
        except (OSError, TypeError) as exc:
            self.last_error = f"failed to save configuration: {exc}"
            return False
