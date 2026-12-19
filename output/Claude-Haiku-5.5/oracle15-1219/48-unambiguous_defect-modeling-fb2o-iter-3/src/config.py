"""Configuration management for the maze project."""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "config.json"
)

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_save_path": "mazes",
    "file_format": ".npy",
    "default_seed": None,
    "default_iterations": 3,
    "default_algorithms": ["dfs", "bfs", "astar"],
    "default_generator": "dfs",
    "default_maze_size": 21,
}


class Config:
    """Holds project settings and optionally loads/saves them as JSON."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.config_path: str = config_path or DEFAULT_CONFIG_PATH

    def load(self, path: Optional[str] = None) -> Dict[str, Any]:
        """Load settings from a JSON file, merging them over the defaults."""
        path = path or self.config_path
        result: Dict[str, Any] = {"success": False, "error": None}
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                raise ValueError("configuration file must contain a JSON object")
            self.settings.update(data)
            self.config_path = path
            result["success"] = True
        except (OSError, ValueError) as exc:
            result["error"] = f"could not load config '{path}': {exc}"
        return result

    def save(self, path: Optional[str] = None) -> Dict[str, Any]:
        """Save current settings to a JSON file."""
        path = path or self.config_path
        result: Dict[str, Any] = {"success": False, "error": None, "path": path}
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self.settings, fh, indent=2)
            result["success"] = True
        except (OSError, TypeError) as exc:
            result["error"] = f"could not save config '{path}': {exc}"
        return result

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or the default."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a setting value."""
        self.settings[key] = value
