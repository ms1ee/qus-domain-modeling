"""Configuration management for the maze system.

Settings can be overridden by loading a JSON file with :meth:`Config.load`.
"""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_start_point": [0, 0],
    "default_algorithms": ["dfs", "bfs", "astar"],
    "default_iterations": 3,
    "file_format": "npy",
    "difficulty_thresholds": {"easy": 15, "medium": 40, "hard": 80},
    "random_seed": None,
}


class Config:
    """Holds configuration settings as a dictionary."""

    def __init__(self, settings: Optional[Dict[str, Any]] = None,
                 source_file: Optional[str] = None) -> None:
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            self.settings.update(copy.deepcopy(settings))
        self.source_file = source_file

    @classmethod
    def load(cls, path: str) -> "Config":
        """Load settings from a JSON file.

        Raises:
            FileNotFoundError: if the file does not exist.
            ValueError: if the file content is not a JSON object.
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
        return cls(data, source_file=path)

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or ``default`` when the key is absent."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a setting value."""
        self.settings[key] = value
