"""Configuration management for the maze system."""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_algorithm": "dfs",
    "default_size": 10,
    "default_start_point": [0, 0],
    "default_wall_count": 0,
    "default_iterations": 5,
    "default_compare_algorithms": ["dfs", "bfs", "astar"],
    "astar_heuristic": "manhattan",
    "random_seed": None,
    "data_directory": "maze_output",
}


class Config:
    """Holds configuration settings and supports JSON persistence."""

    name = "Config"

    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        if settings:
            self.settings.update(settings)

    def get(self, key: str, default: Any = None) -> Any:
        """Return the value of a setting or ``default`` if missing."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a configuration value."""
        self.settings[key] = value

    def save(self, path: str) -> Dict[str, Any]:
        """Save settings to a JSON file and return a status dictionary."""
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            return {"saved": False, "path": path, "error": str(exc)}
        return {"saved": True, "path": path, "error": None}

    @classmethod
    def load(cls, path: str) -> Dict[str, Any]:
        """Load settings from a JSON file.

        Returns a dictionary with keys ``config`` (Config or None),
        ``loaded`` (bool) and ``error`` (str or None).
        """
        if not os.path.isfile(path):
            return {"config": None, "loaded": False, "error": f"file not found: {path}"}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"config": None, "loaded": False, "error": f"invalid configuration file: {exc}"}
        if not isinstance(data, dict):
            return {"config": None, "loaded": False, "error": "configuration root must be a JSON object"}
        return {"config": cls(data), "loaded": True, "error": None}
