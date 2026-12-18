"""Configuration management for the maze project."""

import copy
import json

DEFAULT_START_POINT = [0, 0]
MIN_MAZE_DIMENSION = 3
MAX_MAZE_DIMENSION = 2001
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3
DATA_EXTENSION = ".npy"
METADATA_SUFFIX = ".meta.json"

# (upper bound of complexity score, label); scores at or above the last bound are "expert".
DIFFICULTY_THRESHOLDS = ((20.0, "easy"), (50.0, "medium"), (100.0, "hard"))
DIFFICULTY_TOP_LABEL = "expert"

DEFAULT_CONFIG = {
    "default_start_point": list(DEFAULT_START_POINT),
    "min_maze_dimension": MIN_MAZE_DIMENSION,
    "max_maze_dimension": MAX_MAZE_DIMENSION,
    "supported_generators": list(SUPPORTED_GENERATORS),
    "supported_solvers": list(SUPPORTED_SOLVERS),
    "default_iterations": DEFAULT_ITERATIONS,
    "data_extension": DATA_EXTENSION,
    "metadata_suffix": METADATA_SUFFIX,
}


def load_config(path=None):
    """Return the configuration dictionary.

    If ``path`` is given, the JSON object stored in that file overrides the defaults.
    Raises ValueError if the file does not contain a JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    with open(path, "r", encoding="utf-8") as handle:
        user_config = json.load(handle)
    if not isinstance(user_config, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(user_config)
    return config
