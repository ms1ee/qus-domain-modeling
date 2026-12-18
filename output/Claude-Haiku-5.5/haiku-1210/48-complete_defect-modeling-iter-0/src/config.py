"""Configuration management for the maze project.

Settings are stored as JSON on disk. Missing keys fall back to defaults.
"""
import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_generator": "dfs",
    "default_solver": "astar",
    "default_size": [10, 10],
    "default_start_point": [0, 0],
    "performance_iterations": 3,
    "random_seed": None,
    "save_directory": "outputs",
}

DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


class Config:
    """Loads, stores and saves project configuration."""

    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)

    def load(self):
        """Load settings from the JSON file, merging with defaults.

        Returns:
            dict with keys ``success`` (bool) and ``error`` (str or None).
        """
        if not os.path.isfile(self.config_path):
            return {"success": False, "error": f"config file not found: {self.config_path}"}
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            return {"success": False, "error": f"invalid config file: {exc}"}
        if not isinstance(data, dict):
            return {"success": False, "error": "config file must contain a JSON object"}
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.settings.update(data)
        return {"success": True, "error": None}

    def save(self):
        """Write current settings to the JSON file."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self.settings, fh, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            return {"success": False, "error": f"could not save config: {exc}"}
        return {"success": True, "error": None}

    def get(self, key, default=None):
        """Return a setting value or ``default`` if absent."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value
