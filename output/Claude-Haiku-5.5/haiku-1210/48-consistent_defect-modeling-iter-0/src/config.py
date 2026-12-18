"""Configuration management for the maze project.

Conventions used across the project:
    * Maze matrices use 0 for an open path cell and 1 for a wall.
    * Coordinates are always [row, column].
    * A generated maze of ``size=(rows, cols)`` cells has shape
      ``(2 * rows + 1, 2 * cols + 1)``; cell centres sit at odd indices.
"""

import json
import os

PATH_VALUE = 0
WALL_VALUE = 1

DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

DFS_DTYPE = "uint8"
PRIM_DTYPE = "int32"

# Order: north, south, west, east (as (row delta, column delta)).
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
SUPPORTED_HEURISTICS = ("manhattan", "euclidean")
DEFAULT_ASTAR_HEURISTIC = "manhattan"

DEFAULT_ITERATIONS = 3

DIFFICULTY_EASY_MAX = 20.0
DIFFICULTY_MEDIUM_MAX = 35.0

JSON_EXTENSION = ".json"
NPY_EXTENSION = ".npy"
DISCONNECTED_MAZE_FILE = os.path.join("evaluation", "inputs", "disconnected_maze.npy")

DEFAULTS = {
    "dfs_default_start": list(DFS_DEFAULT_START),
    "prim_default_start": list(PRIM_DEFAULT_START),
    "default_iterations": DEFAULT_ITERATIONS,
    "astar_heuristic": DEFAULT_ASTAR_HEURISTIC,
    "difficulty_easy_max": DIFFICULTY_EASY_MAX,
    "difficulty_medium_max": DIFFICULTY_MEDIUM_MAX,
}


def load_config(path=None):
    """Return configuration values, optionally overridden by a JSON file.

    Unknown keys in the file are ignored. Raises FileNotFoundError or
    ValueError for missing files or malformed content.
    """
    config = dict(DEFAULTS)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError("Configuration file not found: %s" % path)
    with open(path, "r", encoding="utf-8") as handle:
        try:
            overrides = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError("Malformed configuration file: %s" % exc) from exc
    if not isinstance(overrides, dict):
        raise ValueError("Configuration file must contain a JSON object")
    for key in DEFAULTS:
        if key in overrides:
            config[key] = overrides[key]
    return config
