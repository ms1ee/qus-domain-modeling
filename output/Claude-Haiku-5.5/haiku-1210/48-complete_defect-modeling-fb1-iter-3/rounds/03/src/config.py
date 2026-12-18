"""Configuration management for the maze project.

Settings are stored in a dictionary and can be loaded from or saved to
JSON files.
"""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Optional

DEFAULT_SETTINGS: dict = {
    "default_maze_size": 21,
    "default_algorithm": "dfs",
    "default_start_point": [0, 0],
    "performance_iterations": 3,
    "data_directory": "data",
    "heuristic": "manhattan",
}


class Config:
    """Holds project settings with JSON load/save support."""

    def __init__(self, settings: Optional[dict] = None) -> None:
        self.settings: dict = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            if not isinstance(settings, dict):
                raise TypeError("settings must be a dict")
            self.settings.update(settings)

    def get(self, key: str, default: Any = None) -> Any:
        """Return the value of a setting, or ``default`` if it is missing."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set the value of a setting."""
        self.settings[key] = value

    @classmethod
    def from_file(cls, path: str) -> "Config":
        """Load settings from a JSON file.

        Falls back to default settings if the file cannot be read or does
        not contain a JSON object.
        """
        try:
            with open(os.fspath(path), "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                return cls()
            return cls(data)
        except (OSError, ValueError, TypeError):
            return cls()

    def to_file(self, path: str) -> dict:
        """Save the current settings to a JSON file."""
        try:
            with open(os.fspath(path), "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
            return {"success": True, "error_message": None}
        except (OSError, TypeError) as exc:
            return {"success": False, "error_message": f"Failed to save config: {exc}"}
