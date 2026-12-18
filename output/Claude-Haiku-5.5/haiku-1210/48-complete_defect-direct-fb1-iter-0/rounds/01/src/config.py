"""Configuration constants and optional JSON configuration loading for the maze project."""

import json
import os

# Cell values used in every maze matrix (0 = passage, 1 = wall).
WALL = 1
PASSAGE = 0

# Internal state values used by generators.
UNVISITED = 0
VISITED = 1

# Unit steps as (row, col) offsets: up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_START_POINT = [0, 0]
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3

MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"
DEFAULT_SAVE_PATH = "outputs/maze.npy"

# (upper bound of complexity score, difficulty label); scores >= last bound are "expert".
COMPLEXITY_LEVELS = ((20.0, "easy"), (40.0, "medium"), (60.0, "hard"), (80.0, "very hard"))
EXPERT_LEVEL = "expert"

# A* is recommended over BFS when it explores at most this fraction of BFS nodes.
ASTAR_EFFICIENCY_THRESHOLD = 0.8

_DEFAULT_CONFIG = {
    "default_start_point": DEFAULT_START_POINT,
    "default_iterations": DEFAULT_ITERATIONS,
    "default_save_path": DEFAULT_SAVE_PATH,
}


def load_config(path=None):
    """Return configuration values, merging an optional JSON file over the defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        dict: Configuration dictionary. Missing or unreadable files fall back to defaults.
    """
    config = dict(_DEFAULT_CONFIG)
    config["default_start_point"] = list(DEFAULT_START_POINT)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, ValueError):
        return config
    if isinstance(loaded, dict):
        config.update(loaded)
    return config
