"""Configuration management for the maze system.

Settings are stored as a JSON-compatible dictionary. Defaults are built in,
and an optional JSON file can override them.
"""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_save_dir": "data/mazes",
    "default_size": [21, 21],
    "default_algorithm": "dfs",
    "default_iterations": 5,
    "compare_algorithms": ["dfs", "bfs", "astar"],
}


class Config:
    """Holds configuration settings and reads or writes them as JSON."""

    def __init__(self, config_path=None):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.config_path = config_path or ""
        if config_path and os.path.isfile(config_path):
            self.load(config_path)

    def load(self, path=None):
        """Load settings from a JSON file, merging them over the defaults.

        Returns True on success, False if the file is missing or invalid.
        """
        target = path or self.config_path
        if not target:
            return False
        try:
            with open(target, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
        self.settings.update(data)
        self.config_path = target
        return True

    def save(self, path=None):
        """Write current settings to a JSON file. Returns True on success."""
        target = path or self.config_path
        if not target:
            return False
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError:
            return False
        self.config_path = target
        return True

    def get(self, key, default=None):
        """Return a setting value or the default if the key is absent."""
        return self.settings.get(key, default)
