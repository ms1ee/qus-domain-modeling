"""Configuration management for the maze project."""

from __future__ import annotations

import copy
import json
import os

DEFAULT_SETTINGS = {
    "default_dfs_start": [0, 0],
    "default_prim_start": [1, 1],
    "default_size": 21,
    "random_seed": None,
    "wall_removal_tolerance": 1,
    "difficulty_thresholds": {"easy": 35.0, "medium": 65.0},
    "default_algorithms": ["dfs", "bfs", "astar"],
    "default_iterations": 3,
    "data_directory": ".",
}


class Config:
    """Holds project settings with defaults that can be overridden."""

    def __init__(self, settings: dict | None = None) -> None:
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            self.settings.update(copy.deepcopy(settings))

    def get(self, key: str, default=None):
        """Return the value of a setting or a default."""
        return self.settings.get(key, default)

    def set(self, key: str, value) -> None:
        """Set a setting value."""
        self.settings[key] = value

    def save_json(self, path: str) -> dict:
        """Save settings to a JSON file."""
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
            return {"success": True, "file_path": path, "error": None}
        except (OSError, TypeError, ValueError) as exc:
            return {"success": False, "file_path": path, "error": str(exc)}

    @classmethod
    def load_json(cls, path: str) -> "Config":
        """Create a Config from a JSON settings file; falls back to defaults on error."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                raise ValueError("configuration file must contain a JSON object")
            return cls(data)
        except (OSError, ValueError):
            return cls()
