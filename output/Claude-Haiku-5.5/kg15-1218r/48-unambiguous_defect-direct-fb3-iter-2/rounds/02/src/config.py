"""Configuration management for the maze project.

Holds shared constants (cell encoding, default parameters, algorithm names)
and helpers for normalizing algorithm names and loading JSON configuration.
"""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional, Sequence

# Maze cell encoding: 0 = open path, 1 = wall.
PATH = 0
WALL = 1

# Default parameters.
DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = 21
MIN_MAZE_DIMENSION = 2
DEFAULT_ITERATIONS = 3
DEFAULT_WALL_REMOVAL_COUNT = 10
DEFAULT_DATA_DIR = "data"

# Supported algorithm identifiers.
GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

# Complexity score thresholds: score below threshold -> label.
COMPLEXITY_DIFFICULTY_LEVELS = (
    (20.0, "easy"),
    (50.0, "medium"),
    (100.0, "hard"),
)
EXPERT_DIFFICULTY_LABEL = "expert"

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "prim": "prim",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}

DEFAULT_CONFIG: Dict[str, Any] = {
    "default_start_point": list(DEFAULT_START_POINT),
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "default_iterations": DEFAULT_ITERATIONS,
    "default_wall_removal_count": DEFAULT_WALL_REMOVAL_COUNT,
    "data_dir": DEFAULT_DATA_DIR,
}


def normalize_algorithm_name(name: Any, allowed: Sequence[str]) -> str:
    """Return the canonical algorithm name or raise ValueError/TypeError.

    Args:
        name: user supplied algorithm identifier (case-insensitive, aliases allowed).
        allowed: canonical names that are acceptable in the calling context.

    Returns:
        Canonical algorithm name such as "dfs", "bfs", "astar" or "prim".
    """
    if not isinstance(name, str):
        raise TypeError(f"algorithm name must be a string, got {type(name).__name__}")
    canonical = ALGORITHM_ALIASES.get(name.strip().lower())
    if canonical is None or canonical not in allowed:
        raise ValueError(
            f"unsupported algorithm '{name}'; expected one of {list(allowed)}"
        )
    return canonical


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load configuration, merging an optional JSON file over the defaults.

    Args:
        path: path to a JSON file containing a JSON object, or None for defaults.

    Returns:
        A new dictionary with configuration values.

    Raises:
        ValueError: if the file does not exist, is not valid JSON, or does not
            contain a JSON object.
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
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(loaded)
    return config
