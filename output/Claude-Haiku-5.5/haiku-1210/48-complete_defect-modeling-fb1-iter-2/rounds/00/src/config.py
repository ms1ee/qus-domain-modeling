"""Configuration management for the maze project.

Settings are stored as JSON. Missing or invalid configuration files fall back
to the built-in defaults so the program never crashes on configuration errors.
"""

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_size": [21, 21],
    "default_algorithm": "dfs",
    "generation_seed": None,
    "data_directory": "data",
    "performance_iterations": 3,
    "wall_removal_count": 10,
}


class Config:
    """Loads, stores and saves project settings."""

    def __init__(self, config_path=None):
        self.config_path = config_path or os.path.join(os.getcwd(), "config.json")
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load_error = None
        if os.path.isfile(self.config_path):
            self.load()

    def load(self):
        """Load settings from the configuration file.

        Returns:
            True if the file was loaded successfully, False otherwise.
            Error details are stored in ``load_error``.
        """
        try:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                raise ValueError("configuration file must contain a JSON object")
            self.settings.update(data)
            self.load_error = None
            return True
        except (OSError, ValueError) as exc:
            self.load_error = f"failed to load configuration: {exc}"
            return False

    def save(self, path=None):
        """Save settings to a JSON file.

        Returns:
            True on success, False otherwise.
        """
        target = path or self.config_path
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
            return True
        except (OSError, TypeError, ValueError):
            return False

    def get(self, key, default=None):
        """Return the value of a setting or ``default`` if it is missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set the value of a setting."""
        self.settings[key] = value
