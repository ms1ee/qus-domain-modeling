"""Configuration management for the maze project."""
from __future__ import annotations

import copy
import json
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_maze_size": 10,
    "default_algorithm": "dfs",
    "default_start_point": [0, 0],
    "default_iterations": 3,
    "default_wall_count": 0,
    "complexity_weights": {
        "path_length": 0.5,
        "branch_points": 0.3,
        "dead_ends": 0.2,
    },
    "difficulty_thresholds": {
        "easy": 100.0,
        "medium": 300.0,
        "hard": 700.0,
    },
}


class Config:
    """Holds project settings, optionally merged from a JSON file."""

    def __init__(self, config_file_path: Optional[str] = None) -> None:
        self.config_file_path = config_file_path
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.load_error: Optional[str] = None
        if config_file_path:
            self.load(config_file_path)

    def load(self, path: str) -> bool:
        """Load settings from a JSON file. Returns True on success."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self.load_error = f"could not load config file '{path}': {exc}"
            return False
        if not isinstance(data, dict):
            self.load_error = "config file must contain a JSON object"
            return False
        self.settings.update(data)
        self.config_file_path = path
        self.load_error = None
        return True

    def save(self, path: str) -> bool:
        """Write current settings to a JSON file. Returns True on success."""
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            self.load_error = f"could not save config file '{path}': {exc}"
            return False
        return True

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or the default."""
        return self.settings.get(key, default)
