"""Configuration constants and JSON configuration loading for the maze project.

Conventions used across the project:
    * Maze matrices are 2-D numpy arrays of dtype uint8 with values 0 (path) and 1 (wall).
    * All coordinates use [row, column] order.
    * Path lists contain [row, column] coordinates from start to end (inclusive).
    * path_length is the number of cells on the path (len(path)).
"""

import json
import os

WALL = 1
PATH = 0

DEFAULT_START_POINT = (0, 0)
MIN_MAZE_DIMENSION = 3

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")

NEIGHBOR_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_ITERATIONS = 5
MAX_ITERATIONS = 1000

METADATA_SUFFIX = ".meta.json"
SUPPORTED_MAZE_EXTENSIONS = (".npy", ".json")

# Complexity scoring
BRANCH_WEIGHT = 0.5
DEAD_END_WEIGHT = 0.5
SCORE_SCALE = 10.0
DIFFICULTY_LEVELS = (("easy", 5.0), ("medium", 15.0), ("hard", 30.0))
DEFAULT_DIFFICULTY = "expert"


def load_config(path=None):
    """Return configuration values, optionally overridden by a JSON file.

    Args:
        path: Optional path to a JSON object file. Unknown keys are ignored.

    Returns:
        dict with keys 'default_iterations' and 'max_iterations'.

    Raises:
        FileNotFoundError: if the path is given but does not exist.
        ValueError: if the JSON content is malformed or has invalid values.
    """
    cfg = {
        "default_iterations": DEFAULT_ITERATIONS,
        "max_iterations": MAX_ITERATIONS,
    }
    if path is None:
        return cfg
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key in cfg:
        if key in data:
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"configuration '{key}' must be a positive integer")
            cfg[key] = value
    if cfg["default_iterations"] > cfg["max_iterations"]:
        raise ValueError("default_iterations must not exceed max_iterations")
    return cfg
