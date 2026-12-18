"""Configuration management for the maze project (JSON-backed settings)."""

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_start_point": [0, 0],
    "default_generation_algorithm": "dfs",
    "default_iterations": 5,
    "compare_algorithms": ["dfs", "bfs", "astar"],
    "wall_removal_default": 0,
    "random_seed": None,
    "maze_file_extension": ".npy",
    "metadata_file_extension": ".json",
}


class Config:
    """Holds project settings, optionally loaded from and saved to a JSON file."""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.last_error: Optional[str] = None
        if config_path is not None:
            self.load(config_path)

    def load(self, config_path: Optional[str] = None) -> bool:
        """Load settings from a JSON file. Returns True on success."""
        path = config_path or self.config_path
        if path is None:
            self.last_error = "no configuration path provided"
            return False
        if not os.path.isfile(path):
            self.last_error = f"configuration file not found: {path}"
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            self.last_error = f"failed to read configuration: {exc}"
            return False
        if not isinstance(data, dict):
            self.last_error = "configuration file must contain a JSON object"
            return False
        self.settings.update(data)
        self.config_path = path
        self.last_error = None
        return True

    def save(self, config_path: Optional[str] = None) -> bool:
        """Save current settings to a JSON file. Returns True on success."""
        path = config_path or self.config_path
        if path is None:
            self.last_error = "no configuration path provided"
            return False
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            self.last_error = f"failed to write configuration: {exc}"
            return False
        self.config_path = path
        self.last_error = None
        return True

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value or the default when missing."""
        return self.settings.get(key, default)
