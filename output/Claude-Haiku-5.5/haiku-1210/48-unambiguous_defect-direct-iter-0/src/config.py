"""Configuration management for the maze project.

Holds project-wide constants (cell encoding, supported algorithms, limits)
and an optional JSON-based configuration loader.
"""

import json
import os
from copy import deepcopy

# Cell encoding used by every maze matrix in the project.
PATH = 0
WALL = 1

# Movement directions as (row_delta, col_delta): north, east, south, west.
DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_START_POINT = [0, 0]
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 2001
DEFAULT_ITERATIONS = 5

MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "min_maze_size": MIN_MAZE_SIZE,
    "max_maze_size": MAX_MAZE_SIZE,
    "default_iterations": DEFAULT_ITERATIONS,
    "maze_file_extension": MAZE_FILE_EXTENSION,
    "metadata_file_extension": METADATA_FILE_EXTENSION,
}


def load_config(path=None):
    """Return the project configuration dictionary.

    Args:
        path: Optional path to a JSON file whose keys override the defaults.

    Returns:
        dict containing the merged configuration.

    Raises:
        ValueError: If the configuration file cannot be read or is not a JSON object.
    """
    config = deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise ValueError(f"Configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            overrides = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read configuration file {path}: {exc}") from exc
    if not isinstance(overrides, dict):
        raise ValueError("Configuration file must contain a JSON object")
    config.update(overrides)
    return config
