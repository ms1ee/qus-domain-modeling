"""Configuration management for the maze project."""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_generator": "dfs",
    "default_size": 21,
    "default_seed": None,
    "default_solver": "astar",
    "benchmark_algorithms": ["dfs", "bfs", "astar"],
    "benchmark_iterations": 3,
    "wall_removal_count": 0,
    "output_directory": "output",
}


class Config:
    """Holds project settings and reads/writes them as JSON."""

    def __init__(self, config_file: Optional[str] = None) -> None:
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.config_file = config_file
        if config_file is not None and os.path.isfile(config_file):
            self.load(config_file)

    def load(self, config_file: Optional[str] = None) -> dict:
        """Load settings from a JSON file, merging them over the defaults."""
        path = config_file or self.config_file
        if path is None:
            return {"success": False, "error": "no configuration file specified"}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "error": f"cannot read configuration: {exc}"}
        if not isinstance(data, dict):
            return {"success": False, "error": "configuration file must contain a JSON object"}
        self.settings.update(data)
        self.config_file = path
        return {"success": True, "error": None}

    def save(self, config_file: Optional[str] = None) -> dict:
        """Write the current settings to a JSON file."""
        path = config_file or self.config_file
        if path is None:
            return {"success": False, "error": "no configuration file specified"}
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            return {"success": False, "error": f"cannot write configuration: {exc}"}
        self.config_file = path
        return {"success": True, "error": None}

    def get(self, key: str, default: Any = None) -> Any:
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.settings[key] = value
