"""Configuration constants and optional JSON configuration loading."""
from __future__ import annotations

import copy
import json
from typing import Any, Dict, Optional

# Cell values used throughout the project.
PATH_VALUE = 0
WALL_VALUE = 1

# Maze size limits (matrix dimensions).
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001

# Default start point (row, column). Generators snap it to a valid cell.
DEFAULT_START_POINT = (0, 0)

# Algorithm defaults.
DEFAULT_MAZE_ALGORITHM = "dfs"
DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 5
MAX_ITERATIONS = 1000

# Complexity difficulty thresholds: (upper bound exclusive, label).
DIFFICULTY_LEVELS = ((50.0, "Easy"), (150.0, "Medium"), (400.0, "Hard"))
EXPERT_LABEL = "Expert"

# File storage.
NPY_EXTENSION = ".npy"

DEFAULTS: Dict[str, Any] = {
    "min_maze_size": MIN_MAZE_SIZE,
    "max_maze_size": MAX_MAZE_SIZE,
    "default_start_point": list(DEFAULT_START_POINT),
    "default_maze_algorithm": DEFAULT_MAZE_ALGORITHM,
    "default_algorithms": list(DEFAULT_ALGORITHMS),
    "default_iterations": DEFAULT_ITERATIONS,
    "difficulty_levels": [list(item) for item in DIFFICULTY_LEVELS],
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return configuration values, optionally overridden by a JSON file.

    Missing or unreadable files fall back to the built-in defaults.
    """
    config = copy.deepcopy(DEFAULTS)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError):
        return config
    if isinstance(data, dict):
        for key in config:
            if key in data:
                config[key] = data[key]
    return config
