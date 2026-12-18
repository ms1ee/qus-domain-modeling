"""Configuration management for the maze project."""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "base_directory": ".",
    "default_size": 10,
    "default_algorithm": "dfs",
    "default_iterations": 3,
    "compare_algorithms": ["dfs", "bfs", "astar"],
    "random_seed": None,
    "astar_heuristic": "manhattan",
}


class Config:
    """Loads, stores and saves JSON-based configuration settings."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        self.config_path: str = config_path or ""
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.last_error: Optional[str] = None
        if config_path:
            self.load(config_path)

    def load(self, config_path: Optional[str] = None) -> bool:
        """Load settings from a JSON file, merging them over the defaults."""
        path = config_path or self.config_path
        if not path:
            self.last_error = "No configuration path provided"
            return False
        if not os.path.isfile(path):
            self.last_error = f"Configuration file not found: {path}"
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self.last_error = f"Failed to read configuration: {exc}"
            return False
        if not isinstance(data, dict):
            self.last_error = "Configuration root must be a JSON object"
            return False
        self.settings.update(data)
        self.config_path = path
        self.last_error = None
        return True

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or the default."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a setting value."""
        self.settings[key] = value

    def save(self, config_path: Optional[str] = None) -> bool:
        """Write the current settings to a JSON file."""
        path = config_path or self.config_path
        if not path:
            self.last_error = "No configuration path provided"
            return False
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            self.last_error = f"Failed to save configuration: {exc}"
            return False
        self.config_path = path
        self.last_error = None
        return True
