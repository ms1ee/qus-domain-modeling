"""Configuration management for the maze project.

Holds shared constants and an optional JSON configuration loader.
"""

import json
import os

# Maze encoding: 0 = passable cell, 1 = wall.
PATH = 0
WALL = 1

DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = 10
MIN_MAZE_SIZE = 1
MAX_MAZE_SIZE = 500

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
DEFAULT_WALL_COUNT = 10
DEFAULT_SAVE_DIR = "mazes"

# (upper bound of complexity score, difficulty label); scores above the last bound are "expert".
DIFFICULTY_THRESHOLDS = ((100.0, "easy"), (250.0, "medium"), (500.0, "hard"))

DEFAULT_CONFIG = {
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "default_start_point": DEFAULT_START_POINT,
    "default_iterations": DEFAULT_ITERATIONS,
    "default_wall_count": DEFAULT_WALL_COUNT,
    "default_save_dir": DEFAULT_SAVE_DIR,
}


def load_config(path=None):
    """Return configuration merged over defaults.

    If ``path`` is None or does not exist, the defaults are returned.
    Invalid JSON raises ValueError with a clear message.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file {path!r} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        if key in DEFAULT_CONFIG:
            config[key] = value
    return config
