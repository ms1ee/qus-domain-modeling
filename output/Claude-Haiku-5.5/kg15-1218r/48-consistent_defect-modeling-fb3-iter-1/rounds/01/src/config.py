"""Configuration management for the maze project."""

import copy
import json

DEFAULT_SETTINGS = {
    "default_size": 21,
    "dfs_default_start": [0, 0],
    "prim_default_start": [1, 1],
    "default_algorithms": ["dfs", "bfs", "astar"],
    "default_iterations": 3,
    "min_maze_dimension": 3,
    "random_seed": None,
}


class Config:
    """Holds configurable project settings with sensible defaults."""

    def __init__(self, settings=None):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings is not None:
            if not isinstance(settings, dict):
                raise TypeError("settings must be a dictionary")
            self.settings.update(copy.deepcopy(settings))

    def get(self, key, default=None):
        """Return the value of a setting, or ``default`` if it is missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value

    @classmethod
    def from_json(cls, path):
        """Create a Config from a JSON file containing a settings object.

        Raises:
            OSError: if the file cannot be read.
            ValueError: if the JSON content is not an object.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)
