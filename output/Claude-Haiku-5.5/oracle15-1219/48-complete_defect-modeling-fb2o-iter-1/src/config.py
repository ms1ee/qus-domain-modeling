"""Configuration management for the maze project.

Coordinates used throughout the project are [row, column] lists.
Generator start points are given in *cell* coordinates; the returned
start/end points and all path coordinates are in *matrix* coordinates.
"""

import json
import os

DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = 10
MIN_MAZE_SIZE = 1
MAX_MAZE_SIZE = 2000

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
SUPPORTED_HEURISTICS = ("manhattan", "euclidean")
ASTAR_HEURISTIC = "manhattan"

DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000

MAZE_PATH_VALUE = 0
MAZE_WALL_VALUE = 1
ALLOWED_MAZE_VALUES = (0, 1)

MAZE_FILE_SUFFIX = ".npy"
METADATA_SUFFIX = ".json"
MAZE_FORMAT_VERSION = 1

EVALUATION_INPUTS_DIR = os.path.join("evaluation", "inputs")
DISCONNECTED_MAZE_FILE = "disconnected_maze.npy"

COMPLEXITY_WEIGHTS = {
    "path_length": 0.4,
    "branch_points": 0.3,
    "dead_ends": 0.3,
}
COMPLEXITY_PATH_NORMALIZER = 0.5
COMPLEXITY_BRANCH_NORMALIZER = 0.2
COMPLEXITY_DEAD_END_NORMALIZER = 0.2
DIFFICULTY_THRESHOLDS = ((30.0, "Easy"), (60.0, "Medium"), (85.0, "Hard"))
DIFFICULTY_MAX_LABEL = "Very Hard"


def get_default_config():
    """Return a fresh dictionary containing all default configuration values."""
    return {
        "default_start_point": list(DEFAULT_START_POINT),
        "default_maze_size": DEFAULT_MAZE_SIZE,
        "min_maze_size": MIN_MAZE_SIZE,
        "max_maze_size": MAX_MAZE_SIZE,
        "default_iterations": DEFAULT_ITERATIONS,
        "max_iterations": MAX_ITERATIONS,
        "astar_heuristic": ASTAR_HEURISTIC,
        "complexity_weights": dict(COMPLEXITY_WEIGHTS),
    }


def load_config(path=None):
    """Load configuration from a JSON file, merged over the defaults.

    Missing files, unreadable files or invalid JSON fall back to defaults,
    so this function never raises.
    """
    config = get_default_config()
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return config
    if not isinstance(data, dict):
        return config
    for key, value in data.items():
        if key in config:
            if key == "complexity_weights" and isinstance(value, dict):
                merged = dict(COMPLEXITY_WEIGHTS)
                merged.update(value)
                config[key] = merged
            else:
                config[key] = value
    return config
