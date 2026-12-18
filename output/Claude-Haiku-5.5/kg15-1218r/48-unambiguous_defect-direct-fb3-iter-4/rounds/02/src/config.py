"""Configuration management for the maze project."""

import copy
import json
import os

# Cell values in the maze matrix
WALL = 1
PATH = 0

# Orthogonal moves: up, down, left, right (as (row, col) offsets)
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "prim": "prim",
}

MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"

# (upper bound of complexity score, label); anything above the last bound is "expert"
DIFFICULTY_THRESHOLDS = ((50.0, "easy"), (150.0, "medium"), (400.0, "hard"))
DIFFICULTY_TOP_LABEL = "expert"

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "max_cells_per_dimension": 500,
    "default_iterations": 3,
    "difficulty_thresholds": [[50.0, "easy"], [150.0, "medium"], [400.0, "hard"]],
    "difficulty_top_label": "expert",
}

DEFAULT_START_POINT = list(DEFAULT_CONFIG["default_start_point"])
MAX_CELLS_PER_DIMENSION = DEFAULT_CONFIG["max_cells_per_dimension"]
DEFAULT_ITERATIONS = DEFAULT_CONFIG["default_iterations"]


def load_config(path=None):
    """Return a configuration dictionary.

    Defaults are returned when no path is given. When a JSON file path is
    given, its keys override the defaults.

    Raises:
        FileNotFoundError: if the given file does not exist.
        ValueError: if the file does not contain a JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
