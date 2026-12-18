"""Configuration constants and JSON configuration loading."""

import json

WALL = 1
PATH = 0

MIN_MAZE_SIZE = 3
DEFAULT_MAZE_SIZE = (21, 21)
DEFAULT_START_POINT = (0, 0)

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
DEFAULT_WALL_REMOVAL = 10
DEFAULT_DATA_DIR = "data"
EVALUATION_INPUT_DIR = "evaluation/inputs"

DEFAULT_SETTINGS = {
    "maze_size": list(DEFAULT_MAZE_SIZE),
    "start_point": list(DEFAULT_START_POINT),
    "default_generator": "dfs",
    "default_solver": "astar",
    "iterations": DEFAULT_ITERATIONS,
    "wall_removal_count": DEFAULT_WALL_REMOVAL,
    "data_dir": DEFAULT_DATA_DIR,
}


def load_config(path=None):
    """Return configuration settings.

    Defaults are returned when no path is given. When a JSON file is given,
    its known keys override the defaults. Missing or malformed files fall
    back to the defaults without raising.
    """
    settings = dict(DEFAULT_SETTINGS)
    if path is None:
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return settings
    if isinstance(data, dict):
        settings.update({key: value for key, value in data.items() if key in DEFAULT_SETTINGS})
    return settings
