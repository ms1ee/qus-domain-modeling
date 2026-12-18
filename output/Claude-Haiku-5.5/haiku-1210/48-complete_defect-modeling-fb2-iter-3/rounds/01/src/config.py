"""Configuration management for the maze project.

Settings are kept in a dictionary and can optionally be loaded from or saved
to a JSON configuration file.
"""

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_SETTINGS: Dict[str, Any] = {
    "default_save_path": "outputs/mazes",
    "default_maze_size": 21,
    "default_algorithm_iterations": 3,
    "astar_heuristic": "manhattan",
    "random_seed": None,
}


class Config:
    """Holds project settings and reads/writes them as JSON."""

    def __init__(self, config_file_path: Optional[str] = None) -> None:
        self.config_file_path: Optional[str] = config_file_path
        self.settings: Dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.load_error: Optional[str] = None
        if config_file_path is not None:
            self.load(config_file_path)

    def load(self, path: Optional[str] = None) -> bool:
        """Load settings from a JSON file, merging them over the defaults.

        Returns True on success. On failure the defaults are kept and
        ``load_error`` describes the problem.
        """
        path = path or self.config_file_path
        if path is None:
            self.load_error = "No configuration file path was provided."
            return False
        if not os.path.exists(path):
            self.load_error = f"Configuration file not found: {path}"
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            self.load_error = f"Could not read configuration file {path}: {exc}"
            return False
        if not isinstance(data, dict):
            self.load_error = "Configuration file must contain a JSON object."
            return False
        self.settings.update(data)
        self.config_file_path = path
        self.load_error = None
        return True

    def get(self, key: str, default: Any = None) -> Any:
        """Return the value for ``key`` or ``default`` if it is missing."""
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a configuration value."""
        self.settings[key] = value

    def save(self, path: Optional[str] = None) -> bool:
        """Write the current settings to a JSON file. Returns True on success."""
        path = path or self.config_file_path
        if path is None:
            self.load_error = "No configuration file path was provided for saving."
            return False
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.settings, handle, indent=2)
        except OSError as exc:
            self.load_error = f"Could not write configuration file {path}: {exc}"
            return False
        self.config_file_path = path
        return True
