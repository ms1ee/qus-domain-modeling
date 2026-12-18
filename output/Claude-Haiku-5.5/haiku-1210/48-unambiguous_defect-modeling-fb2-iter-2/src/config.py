"""Configuration management for the maze project."""

import copy
import json

DEFAULT_SETTINGS = {
    "default_size": 15,
    "default_algorithm": "dfs",
    "default_start_point": [0, 0],
    "data_dir": None,
    "default_iterations": 3,
    "seed": None,
}


class Config:
    """Holds project settings, optionally loaded from a JSON file."""

    def __init__(self, config_file_path=None):
        self.config_file_path = config_file_path
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load_error = None
        if config_file_path is not None:
            self.load(config_file_path)

    def load(self, path=None):
        """Load settings from a JSON file. Unknown keys are ignored.

        Returns True on success, False otherwise (see ``load_error``).
        """
        target = path or self.config_file_path
        if target is None:
            self.load_error = "no config file path given"
            return False
        try:
            with open(target, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self.load_error = f"cannot read config file: {exc}"
            return False
        if not isinstance(data, dict):
            self.load_error = "config file root must be a JSON object"
            return False
        for key, value in data.items():
            if key in DEFAULT_SETTINGS:
                self.settings[key] = value
        self.config_file_path = target
        self.load_error = None
        return True

    def get(self, key, default=None):
        """Return a setting value or the default if missing."""
        return self.settings.get(key, default)

    def set(self, key, value):
        """Set a setting value."""
        self.settings[key] = value

    def save(self, path=None):
        """Write the current settings to a JSON file.

        Returns a dict with keys ``saved`` (bool), ``path`` and ``error``.
        """
        target = path or self.config_file_path
        if target is None:
            return {"saved": False, "path": None, "error": "no config file path given"}
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            return {"saved": False, "path": target, "error": str(exc)}
        return {"saved": True, "path": target, "error": None}
