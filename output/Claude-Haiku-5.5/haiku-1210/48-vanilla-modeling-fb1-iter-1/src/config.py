"""Configuration management for the maze project (JSON-backed settings)."""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_maze_size": 21,
    "default_algorithm": "dfs",
    "default_start_point": [0, 0],
    "astar_heuristic": "manhattan",
    "performance_iterations": 5,
    "save_directory": "mazes",
    "random_seed": None,
}


class Config:
    """Holds project settings, optionally loaded from a .json file."""

    def __init__(self, config_file: Optional[str] = None) -> None:
        self.config_file: str = str(config_file) if config_file else ""
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.last_error: Optional[str] = None
        if self.config_file:
            self.load()

    def load(self, config_file: Optional[str] = None) -> bool:
        """Load settings from a JSON file, merging into the defaults.

        Returns:
            True on success, False otherwise (see last_error).
        """
        path = config_file or self.config_file
        if not path:
            self.last_error = "No configuration file specified"
            return False
        if not os.path.isfile(path):
            self.last_error = f"Configuration file not found: {path}"
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self.last_error = f"Failed to read configuration file {path}: {exc}"
            return False
        if not isinstance(data, dict):
            self.last_error = f"Configuration file {path} must contain a JSON object"
            return False
        self.settings.update(data)
        self.config_file = path
        self.last_error = None
        return True

    def save(self, config_file: Optional[str] = None) -> bool:
        """Write the current settings to a JSON file."""
        path = config_file or self.config_file
        if not path:
            self.last_error = "No configuration file specified"
            return False
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError) as exc:
            self.last_error = f"Failed to write configuration file {path}: {exc}"
            return False
        self.config_file = path
        self.last_error = None
        return True

    def get(self, key: str, default: Any = None) -> Any:
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.settings[key] = value
