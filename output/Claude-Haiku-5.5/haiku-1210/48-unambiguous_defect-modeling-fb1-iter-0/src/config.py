"""Configuration management for the maze project.

Holds shared constants (cell encoding, default parameters, thresholds) and
provides a helper that merges optional JSON configuration overrides.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Maze cell encoding: 0 = open path, 1 = wall.
PATH = 0
WALL = 1

VALID_GENERATION_ALGORITHMS = ("dfs", "prim")
VALID_SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_START_POINT = (0, 0)
DEFAULT_ITERATIONS = 3
DEFAULT_SAVE_DIRECTORY = os.path.join(PROJECT_ROOT, "output", "mazes")
DEFAULT_EVALUATION_INPUT = os.path.join(
    PROJECT_ROOT, "evaluation", "inputs", "disconnected_maze.npy"
)

# Complexity scoring weights: score = sum(weight * feature).
COMPLEXITY_WEIGHTS = {
    "path_length": 0.5,
    "branch_points": 0.3,
    "dead_ends": 0.2,
}

# (upper bound of score, difficulty label); scores above the last bound are "expert".
COMPLEXITY_DIFFICULTY_THRESHOLDS = (
    (20.0, "easy"),
    (50.0, "medium"),
    (100.0, "hard"),
)

DEFAULT_CONFIG: Dict[str, Any] = {
    "default_iterations": DEFAULT_ITERATIONS,
    "save_directory": DEFAULT_SAVE_DIRECTORY,
    "default_algorithms": list(VALID_SOLVER_ALGORITHMS),
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return configuration merged with optional JSON overrides.

    Unknown keys are ignored. Missing, unreadable or malformed files never
    raise; the defaults are returned instead.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        A new dictionary containing all configuration keys.
    """
    config = dict(DEFAULT_CONFIG)
    config["default_algorithms"] = list(DEFAULT_CONFIG["default_algorithms"])
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError):
        return config
    if not isinstance(data, dict):
        return config
    for key in DEFAULT_CONFIG:
        if key in data:
            config[key] = data[key]
    return config
