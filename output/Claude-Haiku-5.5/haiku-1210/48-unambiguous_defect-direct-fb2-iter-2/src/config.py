"""Configuration management for the maze project.

Holds default constants used across the generator, solver, validator,
data management and performance modules, and provides a JSON loader that
merges user settings over the defaults.
"""

import copy
import json
import os
from typing import Any, Dict, Optional

# Cell encoding: 0 = open path, 1 = wall.
PATH_VALUE = 0
WALL_VALUE = 1

# Coordinates are always [row, column].
DEFAULT_START_POINT = (0, 0)

# Smallest allowed matrix dimension for generated mazes.
MIN_MAZE_SIZE = 3

DEFAULT_GENERATION_ALGORITHM = "dfs"
SUPPORTED_GENERATION_ALGORITHMS = ("dfs", "prim")
SUPPORTED_SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3

# Weights used by the complexity score.
COMPLEXITY_WEIGHTS = {
    "open_cells": 0.1,
    "path_length": 1.0,
    "branch_points": 0.5,
    "dead_ends": 0.5,
}

# (upper bound of score, label); the first matching bound is used.
DIFFICULTY_THRESHOLDS = (
    (30.0, "Easy"),
    (80.0, "Medium"),
    (150.0, "Hard"),
    (float("inf"), "Expert"),
)

# Default directory used by the data manager for relative save/load paths.
DEFAULT_DATA_DIR = "data"

DEFAULT_CONFIG: Dict[str, Any] = {
    "generation_algorithm": DEFAULT_GENERATION_ALGORITHM,
    "maze_size": 21,
    "start_point": list(DEFAULT_START_POINT),
    "seed": None,
    "wall_removal_count": 0,
    "comparison_algorithms": list(DEFAULT_ALGORITHMS),
    "comparison_iterations": DEFAULT_ITERATIONS,
    "data_dir": DEFAULT_DATA_DIR,
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return configuration merged over DEFAULT_CONFIG.

    Args:
        path: Optional path to a JSON file containing a configuration object.
            When None, a copy of the defaults is returned.

    Returns:
        A new dictionary with all default keys present.

    Raises:
        ValueError: If the file cannot be read, is not valid JSON, or does
            not contain a JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise ValueError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"could not read configuration file {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(loaded)
    return config
