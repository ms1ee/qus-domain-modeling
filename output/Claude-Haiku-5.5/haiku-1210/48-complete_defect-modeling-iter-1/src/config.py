"""Configuration management backed by a JSON file."""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_algorithm": "dfs",
    "default_size": [10, 10],
    "default_wall_count": 5,
    "random_seed": None,
    "performance_iterations": 3,
    "compare_algorithms": ["dfs", "bfs", "astar"],
    "maze_save_directory": "mazes",
}


class Config:
    """Holds configuration settings and reads/writes them as JSON."""

    def __init__(self, file_path=None):
        self.file_path = file_path
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if file_path and os.path.isfile(file_path):
            self.load()

    def load(self, file_path=None):
        """Load settings from JSON, merging over the defaults. Returns True on success."""
        path = file_path or self.file_path
        if not path:
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return False
        if not isinstance(data, dict):
            return False
        self.settings.update(data)
        self.file_path = path
        return True

    def save(self, file_path=None):
        """Save settings to JSON. Returns True on success."""
        path = file_path or self.file_path
        if not path:
            return False
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError, ValueError):
            return False
        self.file_path = path
        return True

    def get(self, key, default=None):
        """Return a setting value or the default."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value
