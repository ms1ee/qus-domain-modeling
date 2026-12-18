"""Configuration management for the maze project."""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_CONFIG: Dict[str, Any] = {
    "default_size": 10,
    "default_algorithm": "dfs",
    "default_start_point": [0, 0],
    "max_size": 500,
    "wall_removal_count": 0,
    "random_seed": None,
    "benchmark_iterations": 3,
    "compare_algorithms": ["dfs", "bfs", "astar"],
    "complexity_thresholds": {"easy": 30.0, "medium": 80.0},
}


class Config:
    """Holds project settings; can be loaded from and saved to JSON."""

    def __init__(self, settings: Optional[Dict[str, Any]] = None):
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        if settings is not None:
            if not isinstance(settings, dict):
                raise TypeError("settings must be a dict")
            self.settings.update(copy.deepcopy(settings))

    def get(self, key: str, default: Any = None) -> Any:
        """Return the value of a setting or a default."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a configuration value."""
        self.settings[key] = value

    def save(self, path: str) -> None:
        """Write the configuration to a JSON file.

        Raises:
            OSError: if the file cannot be written.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.settings, handle, indent=2)

    @classmethod
    def load(cls, path: str) -> "Config":
        """Load configuration from a JSON file.

        Raises:
            FileNotFoundError: if the file does not exist.
            ValueError: if the file is not a valid JSON object.
        """
        if not os.path.isfile(path):
            raise FileNotFoundError(f"configuration file not found: {path}")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"configuration file is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)
