"""Configuration management for the maze project.

Holds shared constants (cell encoding, default parameters, supported algorithm
names) and a small JSON-based loader that falls back to defaults.
"""

import json
import os
from typing import Any, Dict, Optional

# Cell encoding used by every maze matrix in the project.
PATH = 0
WALL = 1

# Default start point used by generators when none is given.
DEFAULT_START_POINT = (0, 0)

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001

# Complexity score thresholds: (upper bound exclusive, label). Scores at or
# above the last bound are labelled "Expert".
DIFFICULTY_THRESHOLDS = ((40.0, "Easy"), (100.0, "Medium"), (200.0, "Hard"))

DISCONNECTED_TEST_MAZE = os.path.join("evaluation", "inputs", "disconnected_maze.npy")

DEFAULT_CONFIG: Dict[str, Any] = {
    "default_generator": "dfs",
    "default_solver": "astar",
    "default_iterations": DEFAULT_ITERATIONS,
    "min_maze_size": MIN_MAZE_SIZE,
    "max_maze_size": MAX_MAZE_SIZE,
    "default_start_point": list(DEFAULT_START_POINT),
    "disconnected_test_maze": DISCONNECTED_TEST_MAZE,
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return the configuration dictionary.

    Values from the JSON file at ``path`` override the defaults. If no path is
    given, or the file cannot be read or parsed, the defaults are returned
    and the program keeps running.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        A new dictionary containing the merged configuration.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return config
    if isinstance(data, dict):
        for key, value in data.items():
            if key in DEFAULT_CONFIG:
                config[key] = value
    return config
