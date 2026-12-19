"""Global configuration constants and JSON configuration helpers."""

import copy
import json

WALL = 1
PATH = 0

# Order matters: index d maps to flag d+1 in PRIM cell vectors and d^1 is the opposite direction.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))  # up, down, left, right

DEFAULT_START_POINT = (0, 0)
DEFAULT_MAZE_SIZE = 10
MIN_MAZE_SIZE = 1
MAX_MAZE_SIZE = 500
DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
    "prim": "prim",
}

# (upper bound of score, label); scores at or above the last bound are "Expert".
COMPLEXITY_DIFFICULTY_LEVELS = ((30.0, "Easy"), (60.0, "Medium"), (80.0, "Hard"))
COMPLEXITY_EXPERT_LABEL = "Expert"

NPY_EXTENSION = ".npy"
METADATA_EXTENSION = ".json"
MAZE_FORMAT_VERSION = 1

DEFAULT_CONFIG = {
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "default_start_point": [0, 0],
    "default_iterations": DEFAULT_ITERATIONS,
    "default_generator": "dfs",
    "default_solver": "astar",
}


def normalize_algorithm_name(name):
    """Return the canonical algorithm name (e.g. 'A*' -> 'astar') or None if unknown."""
    if not isinstance(name, str):
        return None
    return ALGORITHM_ALIASES.get(name.strip().lower())


def load_config(path=None):
    """Load configuration from a JSON file, merged over the defaults.

    Missing, unreadable or malformed files fall back to the defaults.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return config
    if isinstance(data, dict):
        for key, value in data.items():
            config[key] = value
    return config


def save_config(config, path):
    """Save a configuration dict to a JSON file. Returns True on success."""
    if not isinstance(config, dict):
        return False
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2)
        return True
    except (OSError, TypeError, ValueError):
        return False
