"""Configuration management for the maze project.

Defaults are defined as module constants and can be overridden through a
JSON configuration file.
"""

import copy
import json
import os

DEFAULT_MAZE_SIZE = 21
DEFAULT_START_POINT = [0, 0]
MAX_MAZE_DIMENSION = 1001
DEFAULT_ALGORITHMS = ["dfs", "bfs", "astar"]
DEFAULT_ITERATIONS = 3
DEFAULT_DATA_DIRECTORY = "data"

DEFAULT_CONFIG = {
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "default_start_point": list(DEFAULT_START_POINT),
    "max_maze_dimension": MAX_MAZE_DIMENSION,
    "default_algorithms": list(DEFAULT_ALGORITHMS),
    "default_iterations": DEFAULT_ITERATIONS,
    "random_seed": None,
    "data_directory": DEFAULT_DATA_DIRECTORY,
}


class Config:
    """Holds configuration values with JSON load/save support."""

    def __init__(self, values=None):
        self._values = copy.deepcopy(DEFAULT_CONFIG)
        self.load_error = None
        if values:
            self._values.update(values)

    @classmethod
    def load(cls, path):
        """Load configuration from a JSON file.

        On any failure the defaults are kept and the error is stored in `load_error`.
        """
        config = cls()
        if not os.path.isfile(path):
            config.load_error = f"configuration file not found: {path}"
            return config
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                raise ValueError("configuration root must be a JSON object")
            config._values.update(data)
        except (OSError, ValueError) as exc:
            config.load_error = f"failed to read configuration: {exc}"
        return config

    def get(self, key, default=None):
        """Return a configuration value, or default if missing."""
        return self._values.get(key, default)

    def set(self, key, value):
        """Set a configuration value."""
        self._values[key] = value

    def to_dict(self):
        """Return a copy of all configuration values."""
        return copy.deepcopy(self._values)

    def save(self, path):
        """Save configuration to a JSON file. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self._values, handle, indent=2)
            return True
        except (OSError, TypeError, ValueError):
            return False
