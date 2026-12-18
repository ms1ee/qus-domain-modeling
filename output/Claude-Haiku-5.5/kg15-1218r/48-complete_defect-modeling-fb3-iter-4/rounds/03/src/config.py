"""JSON-backed configuration management with safe defaults."""

import copy
import json
import os


class Configuration:
    """Holds program settings and loads/saves them from a JSON file."""

    DEFAULTS = {
        "default_size": 21,
        "default_start_point": [0, 0],
        "default_algorithm": "dfs",
        "default_save_path": "data/mazes",
        "performance_iterations": 3,
    }

    def __init__(self, config_file_path="config.json"):
        self.config_file_path = config_file_path
        self.values = copy.deepcopy(self.DEFAULTS)
        self.last_error = ""

    @property
    def default_size(self):
        return self.values["default_size"]

    @property
    def default_start_point(self):
        return list(self.values["default_start_point"])

    def load(self):
        """Load settings from the JSON file. Invalid entries keep their defaults.

        Returns True when the file was read successfully, otherwise False.
        """
        if not os.path.isfile(self.config_file_path):
            self.last_error = "config file not found; using defaults"
            return False
        try:
            with open(self.config_file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self.last_error = f"failed to read config file: {exc}"
            return False
        if not isinstance(data, dict):
            self.last_error = "config file must contain a JSON object"
            return False
        for key in self.DEFAULTS:
            if key in data and self._is_valid(key, data[key]):
                self.values[key] = data[key]
        self.last_error = ""
        return True

    def save(self):
        """Write the current settings to the JSON file. Returns True on success."""
        try:
            directory = os.path.dirname(os.path.abspath(self.config_file_path))
            os.makedirs(directory, exist_ok=True)
            with open(self.config_file_path, "w", encoding="utf-8") as handle:
                json.dump(self.values, handle, indent=2)
        except OSError as exc:
            self.last_error = f"failed to save config file: {exc}"
            return False
        return True

    @staticmethod
    def _is_valid(key, value):
        if key in ("default_size", "performance_iterations"):
            return isinstance(value, int) and not isinstance(value, bool) and value > 0
        if key == "default_start_point":
            return (
                isinstance(value, list)
                and len(value) == 2
                and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in value)
            )
        if key == "default_algorithm":
            return value in ("dfs", "prim")
        if key == "default_save_path":
            return isinstance(value, str) and bool(value)
        return False
