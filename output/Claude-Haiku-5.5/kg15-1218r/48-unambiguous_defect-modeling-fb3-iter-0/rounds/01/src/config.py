"""Configuration management for the maze project."""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_start_point": [0, 0],
    "default_maze_size": 10,
    "default_generator": "dfs",
    "default_solver": "astar",
    "astar_heuristic": "manhattan",
    "default_iterations": 3,
    "random_seed": None,
    "save_format": ".npy",
}


class Config:
    """Holds project settings with defaults that can be overridden."""

    def __init__(self, settings=None):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings is not None:
            if not isinstance(settings, dict):
                raise ValueError("settings must be a dict")
            self.settings.update(copy.deepcopy(settings))

    def get(self, key, default=None):
        """Return the value stored for ``key`` or ``default``."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Store ``value`` under ``key``."""
        self.settings[key] = value

    @classmethod
    def from_json(cls, path):
        """Load settings from a JSON file and return a Config."""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"configuration file not found: {path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in configuration file: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)

    def to_json(self, path):
        """Write the current settings to a JSON file."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, indent=2)
