"""Configuration management for the maze project."""

from __future__ import annotations

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_size": 21,
    "default_algorithm": "dfs",
    "default_save_path": "data/mazes",
    "performance_iterations": 3,
    "random_seed": None,
    "heuristic": "manhattan",
}


class Config:
    """Holds configuration settings that configure project components."""

    def __init__(self, settings=None):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            if not isinstance(settings, dict):
                raise ValueError("settings must be a dictionary")
            self.settings.update(settings)

    def get(self, key, default=None):
        """Return the value of a setting, or default if it is missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a configuration value."""
        self.settings[key] = value

    @classmethod
    def from_json(cls, path):
        """Load configuration from a JSON file.

        Raises:
            OSError: if the file cannot be read.
            ValueError: if the file content is not a JSON object.
        """
        if not os.path.isfile(path):
            raise OSError(f"configuration file not found: {path}")
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)

    def to_json(self, path):
        """Save the configuration to a JSON file. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2, default=str)
            return True
        except (OSError, TypeError, ValueError):
            return False
