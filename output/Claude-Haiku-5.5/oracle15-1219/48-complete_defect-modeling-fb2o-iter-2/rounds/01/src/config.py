"""Configuration management backed by JSON files."""

import copy
import json
import os
from typing import Any, Dict, Optional

DEFAULT_PARAMETERS: Dict[str, Any] = {
    "default_maze_size": 15,
    "default_generation_algorithm": "dfs",
    "default_iterations": 5,
    "comparison_algorithms": ["dfs", "bfs", "astar"],
    "astar_heuristic": "manhattan",
    "save_directory": "mazes",
    "random_seed": None,
}


class Config:
    """Holds configuration parameters and reads/writes them as JSON."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        self.config_path = config_path
        self.parameters: Dict[str, Any] = copy.deepcopy(DEFAULT_PARAMETERS)
        if config_path is not None:
            self.load(config_path)

    def load(self, config_path: Optional[str] = None) -> Dict[str, Any]:
        """Load parameters from a JSON file, merging them over the defaults.

        Returns a status dictionary with keys ``success`` and ``error``.
        """
        path = config_path if config_path is not None else self.config_path
        if not isinstance(path, str) or not path:
            return {"success": False, "error": "config path must be a non-empty string"}
        if not os.path.isfile(path):
            return {"success": False, "error": f"configuration file not found: {path}"}
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            return {"success": False, "error": f"unable to read configuration: {exc}"}
        if not isinstance(data, dict):
            return {"success": False, "error": "configuration root must be a JSON object"}
        self.parameters.update(data)
        self.config_path = path
        return {"success": True, "error": None}

    def save(self, config_path: Optional[str] = None) -> Dict[str, Any]:
        """Write the current parameters to a JSON file."""
        path = config_path if config_path is not None else self.config_path
        if not isinstance(path, str) or not path:
            return {"success": False, "error": "config path must be a non-empty string"}
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.parameters, handle, indent=2)
        except (OSError, TypeError) as exc:
            return {"success": False, "error": f"unable to write configuration: {exc}"}
        self.config_path = path
        return {"success": True, "error": None}

    def get(self, key: str, default: Any = None) -> Any:
        """Return a parameter value or the default."""
        return self.parameters.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set a parameter value."""
        self.parameters[key] = value

    def to_dict(self) -> Dict[str, Any]:
        """Return a copy of all parameters."""
        return copy.deepcopy(self.parameters)
