"""Configuration management for the maze project (JSON-backed settings)."""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_size": 21,
    "default_generation_algorithm": "dfs",
    "default_search_algorithms": ["dfs", "bfs", "astar"],
    "performance_iterations": 5,
    "output_directory": "outputs",
    "random_seed": None,
}


class Config:
    """Holds project settings and reads/writes them as JSON files."""

    def __init__(self, config_file=None):
        self.config_file = config_file
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if config_file is not None:
            self.load(config_file)

    def load(self, config_file=None):
        """Load settings from a JSON file. Returns a status dictionary."""
        path = config_file if config_file is not None else self.config_file
        if not path or not isinstance(path, str):
            return {"success": False, "error": "config file path must be a non-empty string"}
        if not os.path.isfile(path):
            return {"success": False, "error": f"config file not found: {path}"}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "error": f"cannot read config file: {exc}"}
        if not isinstance(data, dict):
            return {"success": False, "error": "config file must contain a JSON object"}
        self.settings.update(data)
        self.config_file = path
        return {"success": True, "error": None}

    def save(self, config_file=None):
        """Write current settings to a JSON file. Returns a status dictionary."""
        path = config_file if config_file is not None else self.config_file
        if not path or not isinstance(path, str):
            return {"success": False, "error": "config file path must be a non-empty string"}
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError) as exc:
            return {"success": False, "error": f"cannot write config file: {exc}"}
        self.config_file = path
        return {"success": True, "error": None}

    def get(self, key, default=None):
        """Return a setting value or the default."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value
