"""Configuration management for the maze project.

The Config class holds a dictionary of settings. Defaults are provided by
DEFAULT_SETTINGS and can be overridden at construction time or from a JSON
file.
"""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Optional

DEFAULT_SETTINGS = {
    "default_start_point": [0, 0],
    "default_maze_size": 21,
    "default_generator": "dfs",
    "default_solver": "astar",
    "performance_iterations": 3,
    "heuristic": "manhattan",
    "default_save_dir": "",
    "complexity_thresholds": {"easy": 30.0, "medium": 80.0, "hard": 150.0},
}


class Config:
    """Holds project settings with sensible defaults."""

    def __init__(self, settings: Optional[dict] = None) -> None:
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings is not None:
            if not isinstance(settings, dict):
                raise TypeError("settings must be a dictionary")
            self.settings.update(copy.deepcopy(settings))

    def get(self, key: str, default: Any = None) -> Any:
        """Return the value of a setting or the given default."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a configuration value."""
        self.settings[key] = value

    @classmethod
    def from_json(cls, path: str) -> "Config":
        """Load configuration from a JSON file.

        Raises:
            FileNotFoundError: if the file does not exist.
            ValueError: if the file is not valid JSON or not a JSON object.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"configuration file not found: {path}")
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON in configuration file: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)

    def save_json(self, path: str) -> None:
        """Write the current settings to a JSON file."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, indent=2, default=str)
