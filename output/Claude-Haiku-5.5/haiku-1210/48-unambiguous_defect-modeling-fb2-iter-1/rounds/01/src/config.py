"""Configuration management for the maze project.

Settings are stored as a JSON object. Missing keys fall back to DEFAULT_SETTINGS.
"""

import json
import os
from copy import deepcopy

DEFAULT_SETTINGS = {
    "default_size": 21,
    "default_algorithm": "dfs",
    "default_iterations": 5,
    "random_seed": None,
    "data_directory": "data",
    "wall_removal_default": 10,
}


class Config:
    """Loads, stores and saves project settings."""

    def __init__(self, config_file_path=None):
        self.config_file_path = config_file_path or ""
        self.settings = deepcopy(DEFAULT_SETTINGS)
        if config_file_path and os.path.isfile(config_file_path):
            self.load()

    def load(self, path=None):
        """Load settings from a JSON file. Returns a status dict."""
        path = path or self.config_file_path
        if not path:
            return {"success": False, "error": "no configuration file path specified"}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "error": f"failed to load configuration: {exc}"}
        if not isinstance(data, dict):
            return {"success": False, "error": "configuration file must contain a JSON object"}
        self.settings.update(data)
        self.config_file_path = path
        return {"success": True, "error": None}

    def save(self, path=None):
        """Save current settings to a JSON file. Returns a status dict."""
        path = path or self.config_file_path
        if not path:
            return {"success": False, "error": "no configuration file path specified"}
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            return {"success": False, "error": f"failed to save configuration: {exc}"}
        self.config_file_path = path
        return {"success": True, "error": None}

    def get(self, key, default=None):
        """Return the value of a setting, or default when missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value

    def create_analyzer(self):
        """Create a PerformanceAnalyzer configured with the stored settings."""
        from utils.performance import PerformanceAnalyzer

        return PerformanceAnalyzer(iterations=int(self.get("default_iterations", 5)))
