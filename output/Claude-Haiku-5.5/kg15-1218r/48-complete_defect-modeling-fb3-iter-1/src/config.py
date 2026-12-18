"""Configuration management for the maze project.

Settings are stored as a JSON object. Missing keys fall back to defaults, and
an unreadable or malformed file never crashes the program: the defaults are
kept and the problem is recorded in ``Config.last_error``.
"""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_generation_algorithm": "dfs",
    "default_maze_size": [21, 21],
    "default_start_point": [0, 0],
    "default_search_algorithms": ["dfs", "bfs", "astar"],
    "performance_iterations": 3,
    "wall_removal_count": 10,
    "random_seed": None,
    "data_save_path": "data/mazes",
}


class Config:
    """Holds project settings and optionally loads them from a JSON file."""

    def __init__(self, config_file_path: Optional[str] = None) -> None:
        self.config_file_path: Optional[str] = config_file_path
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.last_error: Optional[str] = None
        if config_file_path is not None:
            self.load(config_file_path)

    def load(self, path: Optional[str] = None) -> bool:
        """Load settings from a JSON file, merging them over the defaults.

        Returns True on success, False otherwise (see ``last_error``).
        """
        target = path if path is not None else self.config_file_path
        self.last_error = None
        if target is None:
            self.last_error = "No configuration file path was given"
            return False
        target = os.fspath(target)
        if not os.path.isfile(target):
            self.last_error = f"Configuration file not found: {target}"
            return False
        try:
            with open(target, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            self.last_error = f"Cannot read configuration file {target}: {exc}"
            return False
        if not isinstance(data, dict):
            self.last_error = "Configuration file must contain a JSON object"
            return False
        merged = copy.deepcopy(DEFAULT_SETTINGS)
        merged.update(data)
        self.settings = merged
        self.config_file_path = target
        return True

    def save(self, path: Optional[str] = None) -> bool:
        """Write the current settings to a JSON file. Returns success status."""
        target = path if path is not None else self.config_file_path
        self.last_error = None
        if target is None:
            self.last_error = "No configuration file path was given"
            return False
        target = os.fspath(target)
        try:
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            self.last_error = f"Cannot write configuration file {target}: {exc}"
            return False
        self.config_file_path = target
        return True

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or ``default`` when the key is missing."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Update a setting value."""
        self.settings[key] = value


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Convenience helper returning the settings dictionary."""
    return Config(path).settings
