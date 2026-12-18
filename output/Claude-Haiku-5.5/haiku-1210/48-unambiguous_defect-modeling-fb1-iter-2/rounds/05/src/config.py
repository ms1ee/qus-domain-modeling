"""Configuration management for the maze project.

Settings are kept in a plain dictionary and can be persisted as JSON.
"""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "base_directory": "data",
    "file_format": "npy",
    "default_size": [21, 21],
    "default_iterations": 3,
    "default_algorithms": ["dfs", "bfs", "astar"],
    "complexity_weights": {
        "size": 0.1,
        "path_length": 1.0,
        "branch_points": 0.5,
        "dead_ends": 0.5,
    },
    "difficulty_thresholds": {
        "easy": 25.0,
        "medium": 60.0,
        "hard": 120.0,
    },
}


class Config:
    """Holds project settings and supports JSON load/save."""

    def __init__(self, config_path=None, settings=None):
        self.config_path = str(config_path) if config_path else ""
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if self.config_path and os.path.exists(self.config_path):
            self.load()
        if settings:
            self.settings.update(copy.deepcopy(dict(settings)))

    def get(self, key, default=None):
        """Return the setting value for key, or default when absent."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value

    def load(self, path=None):
        """Load settings from a JSON file.

        Returns a status dictionary with keys success and error.
        """
        target = path if path is not None else self.config_path
        if not target:
            return {"success": False, "error": "no configuration path given"}
        try:
            with open(target, "r", encoding="utf-8") as handle:
                document = json.load(handle)
            if not isinstance(document, dict):
                return {"success": False,
                        "error": "configuration file must contain a JSON object"}
            self.settings.update(document)
            self.config_path = target
            return {"success": True, "error": None}
        except (OSError, ValueError) as exc:
            return {"success": False, "error": f"failed to load configuration: {exc}"}

    def save(self, path=None):
        """Save settings to a JSON file.

        Returns a status dictionary with keys success, path and error.
        """
        target = path if path is not None else self.config_path
        if not target:
            return {"success": False, "path": None,
                    "error": "no configuration path given"}
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
            self.config_path = target
            return {"success": True, "path": target, "error": None}
        except (OSError, TypeError, ValueError) as exc:
            return {"success": False, "path": None,
                    "error": f"failed to save configuration: {exc}"}
