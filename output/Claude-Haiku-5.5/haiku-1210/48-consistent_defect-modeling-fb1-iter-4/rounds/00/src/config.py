"""Configuration management for the maze project."""

from __future__ import annotations

import copy
import json
from typing import Any, Dict, List, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_start_dfs": [0, 0],
    "default_start_prim": [1, 1],
    "default_maze_size": [21, 21],
    "min_maze_size": 3,
    "default_iterations": 5,
    "default_algorithms": ["dfs", "bfs", "astar"],
}


class Config:
    """Holds project-wide settings and default starting positions."""

    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            self.settings.update(copy.deepcopy(settings))
        self.default_start_dfs: List[int] = list(self.settings["default_start_dfs"])
        self.default_start_prim: List[int] = list(self.settings["default_start_prim"])

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or a default."""
        return self.settings.get(key, default)

    @classmethod
    def from_json(cls, path: str) -> "Config":
        """Load settings from a JSON file; fall back to defaults on failure."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                return cls()
            return cls(data)
        except (OSError, ValueError, TypeError):
            return cls()
