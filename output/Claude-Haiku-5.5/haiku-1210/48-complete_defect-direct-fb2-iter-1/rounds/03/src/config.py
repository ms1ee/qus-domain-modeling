"""Configuration constants and JSON configuration helpers for the maze project."""

import json
import os
from typing import Any, Dict, Optional

WALL = 1
PATH = 0

DEFAULT_START_POINT = (0, 0)
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001

GENERATION_ALGORITHMS = ("dfs", "prim")
SEARCH_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
DEFAULT_SAVE_DIRECTORY = "evaluation/outputs"

DEFAULT_CONFIG: Dict[str, Any] = {
    "min_maze_size": MIN_MAZE_SIZE,
    "max_maze_size": MAX_MAZE_SIZE,
    "default_iterations": DEFAULT_ITERATIONS,
    "save_directory": DEFAULT_SAVE_DIRECTORY,
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return the configuration dictionary.

    If ``path`` is None, the defaults are returned. Otherwise the JSON file is
    read and its keys override the defaults.

    Raises:
        FileNotFoundError: if the configuration file does not exist.
        ValueError: if the file is not a valid JSON object.
    """
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in configuration file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config


def save_config(config: Dict[str, Any], path: str) -> None:
    """Write a configuration dictionary to a JSON file, creating directories as needed."""
    if not isinstance(config, dict):
        raise TypeError("config must be a dict")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("path must be a non-empty string")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2)
