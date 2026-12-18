"""Configuration management for the maze project."""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_SETTINGS = {
    "default_generator": "dfs",
    "default_solver": "astar",
    "default_maze_size": [21, 21],
    "default_start_point": [0, 0],
    "random_seed": None,
    "benchmark_iterations": 3,
    "save_directory": "data/mazes",
    "algorithms": ["dfs", "bfs", "astar"],
}


class Config:
    """Holds project settings with defaults that can be overridden."""

    def __init__(self, settings=None):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings is not None:
            if not isinstance(settings, dict):
                raise TypeError("settings must be a dictionary")
            self.settings.update(settings)

    @classmethod
    def from_json(cls, path):
        """Load settings from a JSON file.

        Raises:
            OSError: if the file cannot be read.
            ValueError: if the JSON content is invalid or not an object.
        """
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON configuration: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration JSON must contain an object")
        return cls(data)

    def save_json(self, path):
        """Write the current settings to a JSON file."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, indent=2)

    def get(self, key, default=None):
        """Return a setting value or the default when missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value

    @staticmethod
    def project_path(*parts):
        """Return an absolute path relative to the project root."""
        return os.path.join(PROJECT_ROOT, *parts)
