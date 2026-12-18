"""Configuration constants and settings loader for the maze project."""

import copy
import json
import os

WALL = 1
PATH = 0

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")
ALGORITHM_ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}

DEFAULT_START_POINT = (0, 0)
DEFAULT_ITERATIONS = 3
DEFAULT_MAZE_SIZE = 21
MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"
DEFAULT_DATA_DIR = os.path.join("evaluation", "outputs")

# (upper bound of complexity score, label); the first bound the score is below wins.
DIFFICULTY_LEVELS = (
    (25.0, "Easy"),
    (50.0, "Medium"),
    (75.0, "Hard"),
    (float("inf"), "Expert"),
)

DEFAULTS = {
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "default_iterations": DEFAULT_ITERATIONS,
    "data_dir": DEFAULT_DATA_DIR,
    "random_seed": None,
}


def load_config(path=None):
    """Return configuration settings, merging an optional JSON file over defaults.

    Missing or unreadable files silently fall back to the defaults.
    """
    settings = copy.deepcopy(DEFAULTS)
    if path is None:
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return settings
    if isinstance(data, dict):
        for key in settings:
            if key in data:
                settings[key] = data[key]
    return settings
