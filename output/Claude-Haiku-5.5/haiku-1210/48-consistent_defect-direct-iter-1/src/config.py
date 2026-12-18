"""Configuration management for the maze project.

Conventions used across the project:
    * Maze matrices are 2-D numpy arrays where 0 marks a passable path cell
      and 1 marks a wall.
    * Coordinates are always [row, column] pairs.
"""

import copy
import json

WALL = 1
PATH = 0

# Directions as (row delta, column delta): up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
# Index of the opposite direction for each entry of DIRECTIONS.
OPPOSITE_DIRECTION = (1, 0, 3, 2)

DEFAULT_DFS_START = [0, 0]
DEFAULT_PRIM_START = [1, 1]
DEFAULT_MAZE_SIZE = 21
DEFAULT_ITERATIONS = 3
JSON_INDENT = 2

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}

GENERATION_ALGORITHMS = ("dfs", "prim")
SEARCH_ALGORITHMS = ("dfs", "bfs", "astar")

# Complexity score thresholds used for difficulty levels.
DIFFICULTY_THRESHOLDS = {"medium": 15.0, "hard": 30.0}

_DEFAULTS = {
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "default_iterations": DEFAULT_ITERATIONS,
    "dfs_start": list(DEFAULT_DFS_START),
    "prim_start": list(DEFAULT_PRIM_START),
    "json_indent": JSON_INDENT,
    "difficulty_thresholds": dict(DIFFICULTY_THRESHOLDS),
}


def get_default_config():
    """Return a fresh copy of the default configuration dictionary."""
    return copy.deepcopy(_DEFAULTS)


def load_config(path=None):
    """Load configuration, optionally overriding defaults from a JSON file.

    Only keys that already exist in the default configuration are accepted.
    Raises ValueError if the file cannot be read or does not contain a JSON object.
    """
    config = get_default_config()
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path!r}: {exc}") from exc
    if not isinstance(user_config, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in user_config.items():
        if key in config:
            config[key] = value
    return config
