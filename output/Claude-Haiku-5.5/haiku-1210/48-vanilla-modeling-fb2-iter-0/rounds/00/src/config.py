"""Configuration management for the maze project."""

import json
import copy

DEFAULT_SETTINGS = {
    "default_size": 10,
    "default_start_point": [0, 0],
    "default_algorithm": "dfs",
    "default_iterations": 3,
    "compare_algorithms": ["dfs", "bfs", "astar"],
    "data_dir": "data",
}


class Config:
    """Holds project configuration values with optional JSON loading."""

    def __init__(self, settings=None):
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings is not None:
            if not isinstance(settings, dict):
                raise TypeError("settings must be a dict")
            self.settings.update(settings)
        self.default_start_point = self._validate_point(
            self.settings["default_start_point"]
        )

    @staticmethod
    def _validate_point(point):
        try:
            values = list(point)
        except TypeError as exc:
            raise TypeError("default_start_point must be a [row, column] sequence") from exc
        if len(values) != 2:
            raise ValueError("default_start_point must contain exactly two values")
        return [int(values[0]), int(values[1])]

    @classmethod
    def from_json(cls, path):
        """Create a configuration from a JSON file."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except OSError as exc:
            raise ValueError(f"cannot read configuration file: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in configuration file: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)

    def get(self, key, default=None):
        """Return a setting value or a default."""
        return self.settings.get(key, default)
