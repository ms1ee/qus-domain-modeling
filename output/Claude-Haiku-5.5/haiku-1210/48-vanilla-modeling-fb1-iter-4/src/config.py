"""Configuration management for the maze system.

Provides default settings and optional loading/saving of JSON configuration files.
"""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_size": 10,
    "default_start_point": [0, 0],
    "default_generation_algorithm": "dfs",
    "default_save_path": "data/mazes",
    "default_iterations": 5,
    "compare_algorithms": ["dfs", "bfs", "astar"],
    "random_seed": None,
}


class Config:
    """Holds configuration settings, optionally loaded from a JSON file."""

    def __init__(self, config_file=None):
        self.config_file = config_file
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.last_error = None
        if config_file is not None:
            self.load(config_file)

    def load(self, config_file=None):
        """Load settings from a JSON file. Returns True on success."""
        path = config_file if config_file is not None else self.config_file
        if path is None:
            self.last_error = "no configuration file specified"
            return False
        if not os.path.isfile(path):
            self.last_error = f"configuration file not found: {path}"
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self.last_error = f"failed to read configuration file: {exc}"
            return False
        if not isinstance(data, dict):
            self.last_error = "configuration file must contain a JSON object"
            return False
        self.config_file = path
        self.settings.update(data)
        self.last_error = None
        return True

    def save(self, config_file=None):
        """Save settings to a JSON file. Returns True on success."""
        path = config_file if config_file is not None else self.config_file
        if path is None:
            self.last_error = "no configuration file specified"
            return False
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            self.last_error = f"failed to write configuration file: {exc}"
            return False
        self.config_file = path
        self.last_error = None
        return True

    def get(self, key, default=None):
        """Return a setting value or the default if missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value
