"""Configuration management for the maze project.

The configuration holds default starting points used by the generators and
can be loaded from or saved to a JSON file.
"""

import json
import os

import numpy as np


DEFAULT_START_DFS = [0, 0]
DEFAULT_START_PRIM = [1, 1]


def _check_point_list(value, name):
    """Validate that value is a [row, column] list of ints and return a copy."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{name} must be a [row, column] list")
    result = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            raise ValueError(f"{name} must contain only integers")
        result.append(int(item))
    return result


class Config:
    """Holds project configuration such as default generator start points."""

    def __init__(self, config_path=None, default_start_dfs=None, default_start_prim=None):
        self.default_start_dfs = _check_point_list(
            default_start_dfs if default_start_dfs is not None else DEFAULT_START_DFS,
            "default_start_dfs",
        )
        self.default_start_prim = _check_point_list(
            default_start_prim if default_start_prim is not None else DEFAULT_START_PRIM,
            "default_start_prim",
        )
        self.config_path = config_path
        if config_path is not None:
            self.load(config_path)

    def to_dict(self):
        """Return the configuration as a plain dictionary."""
        return {
            "default_start_dfs": list(self.default_start_dfs),
            "default_start_prim": list(self.default_start_prim),
        }

    def load(self, config_path):
        """Load configuration values from a JSON file.

        Raises:
            FileNotFoundError: if the file does not exist.
            ValueError: if the file content is not a valid configuration.
        """
        if not os.path.isfile(config_path):
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in configuration file: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("Configuration file must contain a JSON object")
        if "default_start_dfs" in data:
            self.default_start_dfs = _check_point_list(data["default_start_dfs"], "default_start_dfs")
        if "default_start_prim" in data:
            self.default_start_prim = _check_point_list(data["default_start_prim"], "default_start_prim")
        self.config_path = config_path

    def save(self, config_path=None):
        """Save configuration values to a JSON file and return the path used."""
        path = config_path or self.config_path
        if not path:
            raise ValueError("No configuration path given")
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        self.config_path = path
        return path
