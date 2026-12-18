"""Configuration management for the maze project."""

import copy
import json
import os
import warnings

MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001

DEFAULT_START_POINT = [0, 0]

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "prim": "prim",
}

# Four-neighbourhood as (row delta, column delta): up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_ITERATIONS = 3
MAZE_FILE_EXTENSION = ".npy"

# (upper bound of complexity score, label); scores at or above the last bound
# fall into the final "Very Hard" bucket.
DIFFICULTY_THRESHOLDS = ((100, "Easy"), (300, "Medium"), (700, "Hard"))

DEFAULT_CONFIG = {
    "min_maze_size": MIN_MAZE_SIZE,
    "max_maze_size": MAX_MAZE_SIZE,
    "default_start_point": list(DEFAULT_START_POINT),
    "default_iterations": DEFAULT_ITERATIONS,
    "data_dir": "evaluation/inputs",
}


def load_config(path=None):
    """Return the configuration dictionary.

    Defaults are returned when no path is given. When a JSON file path is
    given, its top-level keys override the defaults. Read or parse problems
    produce a warning and the defaults are returned.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        warnings.warn(f"configuration file not found: {path}; using defaults")
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            config.update(data)
        else:
            warnings.warn("configuration file must contain a JSON object; using defaults")
    except (OSError, json.JSONDecodeError) as exc:
        warnings.warn(f"could not read configuration file {path}: {exc}; using defaults")
    return config
