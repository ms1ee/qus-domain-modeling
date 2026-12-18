"""Configuration constants and optional JSON configuration loading."""

import json
import os
from typing import Any, Dict, Optional

# Cell encoding used by every maze matrix in the system.
PATH = 0
WALL = 1

# Default starting point requested by the PRD ([row, column]).
DEFAULT_START_POINT = (0, 0)

# Smallest accepted maze dimension (one cell surrounded by walls).
MIN_MAZE_SIZE = 3

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")

# Accepted spellings mapped to canonical algorithm names.
ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
    "prim": "prim",
}

DEFAULT_ITERATIONS = 3

# Mazes with more open cells than this are considered "large" for recommendations.
LARGE_MAZE_OPEN_CELLS = 2500

MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "default_start_point": [0, 0],
    "min_maze_size": MIN_MAZE_SIZE,
    "default_iterations": DEFAULT_ITERATIONS,
    "large_maze_open_cells": LARGE_MAZE_OPEN_CELLS,
    "default_save_directory": "outputs",
}


def normalize_algorithm(name: Any) -> Optional[str]:
    """Return the canonical algorithm name, or None if the name is unknown or not a string."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace(" ", "")
    return ALGORITHM_ALIASES.get(key)


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return configuration values, optionally overridden by a JSON file.

    Raises ValueError with a descriptive message if the file cannot be read
    or does not contain a JSON object.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise ValueError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
