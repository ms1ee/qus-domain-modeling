"""Configuration management for the maze project.

Settings are stored as a nested dictionary of sections. Each section can be
partially overridden by a user supplied dictionary or a JSON file.
"""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "maze": {
        "default_size": 10,
        "default_algorithm": "dfs",
        "default_start_point": [0, 0],
    },
    "search": {
        "heuristic": "manhattan",
        "default_algorithms": ["dfs", "bfs", "astar"],
    },
    "performance": {
        "iterations": 5,
    },
    "data": {
        "default_save_dir": "mazes",
    },
}


class Config:
    """Holds project settings with defaults and optional overrides."""

    def __init__(self, settings=None):
        if settings is not None and not isinstance(settings, dict):
            raise TypeError("settings must be a dictionary")
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            for key, value in settings.items():
                if isinstance(value, dict) and isinstance(self.settings.get(key), dict):
                    self.settings[key].update(copy.deepcopy(value))
                else:
                    self.settings[key] = copy.deepcopy(value)

    def get(self, section, key, default=None):
        """Return a setting value or the default when it does not exist."""
        block = self.settings.get(section, {})
        if not isinstance(block, dict):
            return default
        return block.get(key, default)

    def set(self, section, key, value):
        """Set a setting value inside a section."""
        self.settings.setdefault(section, {})[key] = value

    @classmethod
    def from_json(cls, path):
        """Create a Config from a JSON file."""
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)

    def to_json(self, path):
        """Write the current settings to a JSON file."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, indent=2)
        return path
