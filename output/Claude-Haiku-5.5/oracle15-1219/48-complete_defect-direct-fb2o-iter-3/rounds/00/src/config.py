"""Configuration constants and optional JSON configuration loading."""

import copy
import json
import os
from typing import Any, Dict, Optional, Tuple

# Maze cell encoding
PATH = 0
WALL = 1

# Four-neighbourhood moves as (row, col) offsets
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_START = (0, 0)
DEFAULT_MAZE_SIZE = 21

SUPPORTED_GENERATORS: Tuple[str, ...] = ("dfs", "prim")
SUPPORTED_SOLVERS: Tuple[str, ...] = ("dfs", "bfs", "astar")
DEFAULT_COMPARE_ALGORITHMS = ["dfs", "bfs", "astar"]
DEFAULT_ITERATIONS = 3

# Complexity scoring: ratios are divided by these values and capped at 1.0
COMPLEXITY_NORMALIZATION = {"path": 0.3, "branch": 0.15, "dead_end": 0.15}
COMPLEXITY_WEIGHTS = {"path": 0.5, "branch": 0.25, "dead_end": 0.25}

# (upper bound exclusive, label)
DIFFICULTY_LEVELS: Tuple[Tuple[float, str], ...] = (
    (25.0, "Easy"),
    (50.0, "Medium"),
    (75.0, "Hard"),
    (100.0001, "Expert"),
)

DEFAULT_CONFIG: Dict[str, Any] = {
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "default_generator": "dfs",
    "default_iterations": DEFAULT_ITERATIONS,
    "compare_algorithms": list(DEFAULT_COMPARE_ALGORITHMS),
    "data_dir": "data/mazes",
    "evaluation_input_dir": "evaluation/inputs",
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return configuration merged over defaults.

    Args:
        path: Optional JSON file path. Missing or invalid files fall back to defaults.

    Returns:
        Configuration dictionary.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as fh:
            loaded = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return config
    if isinstance(loaded, dict):
        config.update(loaded)
    return config
