"""Configuration management backed by JSON files."""

from __future__ import annotations

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_size": [21, 21],
    "default_algorithm": "dfs",
    "pathfinding_algorithm": "astar",
    "performance_iterations": 3,
    "wall_removal_count": 10,
    "save_directory": "mazes",
}


class Config:
    """Hold program settings, optionally loaded from and saved to a JSON file.

    Attributes:
        settings: dictionary of configuration values.
        config_path: path of the configuration file ("" when unused).
    """

    def __init__(self, config_path=None):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.config_path = config_path or ""
        if config_path and os.path.isfile(config_path):
            self.load(config_path)

    def load(self, path=None):
        """Load settings from a JSON file, merging with defaults.

        Returns:
            dict with success (bool) and error (str or None).
        """
        path = path or self.config_path
        if not path:
            return {"success": False, "error": "no configuration path given"}
        if not os.path.isfile(path):
            return {"success": False, "error": f"configuration file not found: {path}"}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "error": f"cannot read configuration: {exc}"}
        if not isinstance(data, dict):
            return {"success": False, "error": "configuration root must be a JSON object"}
        self.settings.update(data)
        self.config_path = path
        return {"success": True, "error": None}

    def save(self, path=None):
        """Save settings as JSON.

        Returns:
            dict with success (bool), path and error (str or None).
        """
        path = path or self.config_path
        if not path:
            return {"success": False, "path": None, "error": "no configuration path given"}
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError) as exc:
            return {"success": False, "path": path, "error": f"cannot save configuration: {exc}"}
        self.config_path = path
        return {"success": True, "path": path, "error": None}

    def get(self, key, default=None):
        """Return a setting value or the default."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value
