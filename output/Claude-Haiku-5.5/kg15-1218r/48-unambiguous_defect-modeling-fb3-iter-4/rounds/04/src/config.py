"""Configuration management backed by JSON files."""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_maze_size": 21,
    "default_generator": "dfs",
    "default_path_algorithm": "astar",
    "data_directory": "mazes",
    "performance_iterations": 3,
    "file_format": "npy",
    "metadata_extension": ".json",
    "random_seed": None,
}


class Config:
    """Holds configuration settings and optionally persists them to JSON."""

    def __init__(self, settings=None, config_file_path=None):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.config_file_path = config_file_path
        if settings:
            self.settings.update(settings)
        if config_file_path and os.path.isfile(config_file_path):
            self.load(config_file_path)

    def get(self, key, default=None):
        """Return the value of a setting, or default if it is missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value

    def load(self, path=None):
        """Load settings from a JSON file.

        Returns a dict with keys success (bool) and error (str or None).
        """
        path = path or self.config_file_path
        if not path:
            return {"success": False, "error": "no configuration file path given"}
        if not os.path.isfile(path):
            return {"success": False, "error": f"configuration file not found: {path}"}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "error": f"failed to read configuration: {exc}"}
        if not isinstance(data, dict):
            return {"success": False, "error": "configuration file must contain a JSON object"}
        self.settings.update(data)
        self.config_file_path = path
        return {"success": True, "error": None}

    def save(self, path=None):
        """Save current settings to a JSON file.

        Returns a dict with keys success (bool) and error (str or None).
        """
        path = path or self.config_file_path
        if not path:
            return {"success": False, "error": "no configuration file path given"}
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError) as exc:
            return {"success": False, "error": f"failed to save configuration: {exc}"}
        self.config_file_path = path
        return {"success": True, "error": None}
