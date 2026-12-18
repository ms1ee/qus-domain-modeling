"""Configuration management for the maze project.

Holds global constants (cell encoding, default start points, supported
algorithm names) and a small, JSON-backed configuration container.
"""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any, Dict, Optional

# Cell encoding used by every maze matrix in the project.
PATH: int = 0
WALL: int = 1

# Default starting points (in cell coordinates for generators).
DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_CONFIG: Dict[str, Any] = {
    "default_iterations": 3,
    "default_compare_algorithms": ["dfs", "bfs", "astar"],
    "complexity_reference_cells": 10,
    "difficulty_thresholds": {"medium": 4.0, "hard": 10.0},
    "default_save_dir": "output",
}


class Config:
    """Simple configuration container with JSON persistence."""

    def __init__(self, overrides: Optional[Dict[str, Any]] = None) -> None:
        self._data: Dict[str, Any] = deepcopy(DEFAULT_CONFIG)
        if overrides:
            self._data.update(deepcopy(dict(overrides)))

    def get(self, key: str, default: Any = None) -> Any:
        """Return the configuration value for ``key`` or ``default``."""
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set configuration value ``key`` to ``value``."""
        self._data[key] = value

    def as_dict(self) -> Dict[str, Any]:
        """Return a deep copy of all configuration values."""
        return deepcopy(self._data)

    @classmethod
    def from_json(cls, path: str) -> "Config":
        """Load a configuration from a JSON file.

        Raises:
            OSError: if the file cannot be read.
            ValueError: if the content is not a JSON object.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        return cls(data)

    def to_json(self, path: str) -> None:
        """Write the configuration to a JSON file."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, indent=2)


CONFIG = Config()
