"""JSON backed configuration management."""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_generation_algorithm": "dfs",
    "default_maze_size": 10,
    "default_iterations": 3,
    "performance_algorithms": ["dfs", "bfs", "astar"],
    "save_directory": "outputs",
    "random_seed": None,
}


class Config:
    """Load, query and persist configuration settings.

    Attributes:
        config_path: path of the JSON configuration file (or None).
        settings: dict of current settings.
    """

    def __init__(self, config_path=None):
        self.config_path = config_path
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if config_path is not None and os.path.exists(config_path):
            self.load(config_path)

    def load(self, path=None):
        """Load settings from a JSON file, merging over defaults.

        Returns:
            dict with success (bool) and error (str or None).
        """
        path = path or self.config_path
        if not path:
            return {"success": False, "error": "No configuration path given."}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "error": f"Cannot read configuration: {exc}"}
        if not isinstance(data, dict):
            return {"success": False, "error": "Configuration file must contain a JSON object."}
        self.settings.update(data)
        self.config_path = path
        return {"success": True, "error": None}

    def save(self, path=None):
        """Persist settings to a JSON file."""
        path = path or self.config_path
        if not path:
            return {"success": False, "error": "No configuration path given."}
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            return {"success": False, "error": f"Cannot write configuration: {exc}"}
        self.config_path = path
        return {"success": True, "error": None}

    def get(self, key, default=None):
        """Return a setting value or ``default``."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value
