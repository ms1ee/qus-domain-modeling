"""Configuration management for the maze project.

Settings are kept in a plain dictionary and can be persisted as JSON.
"""

from __future__ import annotations

import copy
import json
import os
from typing import Any

DEFAULT_SETTINGS: dict[str, Any] = {
    "default_save_path": "outputs/maze.npy",
    "default_size": 21,
    "default_start_point": [0, 0],
    "default_iterations": 3,
    "default_algorithms": ["dfs", "bfs", "astar"],
    "random_seed": None,
}


class Config:
    """Holds project settings and optionally loads them from a JSON file."""

    def __init__(self, config_file_path: str | None = None) -> None:
        self.settings: dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.config_file_path: str = config_file_path or ""
        if config_file_path and os.path.exists(config_file_path):
            self.load(config_file_path)

    def load(self, path: str) -> dict:
        """Load settings from a JSON file, merging them over the defaults.

        Returns a status dictionary with keys ``success`` and ``error``.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "error": f"Failed to load config: {exc}"}
        if not isinstance(data, dict):
            return {"success": False, "error": "Config file must contain a JSON object"}
        self.settings.update(data)
        self.config_file_path = path
        return {"success": True, "error": None}

    def save(self, path: str | None = None) -> dict:
        """Write the current settings to a JSON file."""
        target = path or self.config_file_path
        if not target:
            return {"success": False, "error": "No config file path specified"}
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            return {"success": False, "error": f"Failed to save config: {exc}"}
        self.config_file_path = target
        return {"success": True, "error": None}

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or ``default`` when missing."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Update a setting value."""
        self.settings[key] = value
