"""Configuration management for the maze project."""

import copy
import json

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "min_maze_size": 3,
    "max_maze_size": 1001,
    "default_iterations": 5,
    "random_seed": None,
    "default_save_dir": "mazes",
    "complexity_thresholds": {"easy": 50, "medium": 150, "hard": 400},
}


class Config:
    """Mutable configuration container with JSON persistence."""

    def __init__(self, values=None):
        self._values = copy.deepcopy(DEFAULT_CONFIG)
        if values is not None:
            self.update(values)

    def get(self, key, default=None):
        """Return the value for ``key`` or ``default`` if missing."""
        return self._values.get(key, default)

    def set(self, key, value):
        """Set a known configuration key."""
        if key not in DEFAULT_CONFIG:
            raise KeyError(f"unknown configuration key: {key!r}")
        self._values[key] = value

    def update(self, values):
        """Set several keys from a dictionary."""
        if not isinstance(values, dict):
            raise TypeError("configuration values must be a dict")
        for key, value in values.items():
            self.set(key, value)

    def as_dict(self):
        """Return a deep copy of all configuration values."""
        return copy.deepcopy(self._values)

    @classmethod
    def from_json(cls, path):
        """Create a configuration from a JSON file."""
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except OSError as exc:
            raise ValueError(f"cannot read configuration file {path!r}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"configuration file {path!r} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        try:
            return cls(data)
        except KeyError as exc:
            raise ValueError(f"invalid configuration: {exc}") from exc

    def to_json(self, path):
        """Write the configuration to a JSON file."""
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self._values, fh, indent=2)
        except OSError as exc:
            raise ValueError(f"cannot write configuration file {path!r}: {exc}") from exc


_CONFIG = Config()


def get_config():
    """Return the active global configuration."""
    return _CONFIG


def load_config(path):
    """Replace the global configuration with one loaded from ``path``."""
    global _CONFIG
    _CONFIG = Config.from_json(path)
    return _CONFIG
