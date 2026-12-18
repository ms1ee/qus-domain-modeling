"""Configuration management for the maze problem project.

All tunable constants live here so that the generators, solvers, validator,
data manager and performance analyzer share one source of truth.
"""

import json
import os
from typing import Any, Dict, Optional

# Maze dimensions (rows / columns) accepted by the generators.
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001

# Cell encoding used in every maze matrix: 0 = path, 1 = wall.
PATH_VALUE = 0
WALL_VALUE = 1

# Default starting coordinates ([row, column]) for each generator.
DEFAULT_DFS_START = [0, 0]
DEFAULT_PRIM_START = [1, 1]

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Number of repetitions used when benchmarking algorithms.
DEFAULT_ITERATIONS = 3

# File extensions handled by the data manager.
JSON_EXTENSION = ".json"
NPY_EXTENSION = ".npy"

# (minimum complexity score, label), evaluated from the top down.
DIFFICULTY_LEVELS = (
    (15.0, "Hard"),
    (7.0, "Medium"),
    (0.0, "Easy"),
)


def get_config() -> Dict[str, Any]:
    """Return a dictionary with the default project configuration."""
    return {
        "min_maze_size": MIN_MAZE_SIZE,
        "max_maze_size": MAX_MAZE_SIZE,
        "path_value": PATH_VALUE,
        "wall_value": WALL_VALUE,
        "default_dfs_start": list(DEFAULT_DFS_START),
        "default_prim_start": list(DEFAULT_PRIM_START),
        "supported_generators": list(SUPPORTED_GENERATORS),
        "supported_solvers": list(SUPPORTED_SOLVERS),
        "default_iterations": DEFAULT_ITERATIONS,
        "json_extension": JSON_EXTENSION,
        "npy_extension": NPY_EXTENSION,
    }


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load configuration overrides from a JSON file.

    Only keys that already exist in :func:`get_config` may be overridden.
    Raises ValueError when the file cannot be parsed.
    """
    config = get_config()
    if path is None:
        return config
    if not os.path.isfile(path):
        raise ValueError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            overrides = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(overrides, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in overrides.items():
        if key in config:
            config[key] = value
    return config
