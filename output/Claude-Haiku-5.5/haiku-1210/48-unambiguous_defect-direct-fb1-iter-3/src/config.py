"""Configuration management for the maze project."""

import copy
import json

# Cell encoding used by every maze matrix in the project.
PATH_VALUE = 0
WALL_VALUE = 1

DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = 21
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 501

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
COMPLEXITY_SCALE = 200.0

# (row offset, column offset) for the four orthogonal neighbours.
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_CONFIG = {
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "min_maze_size": MIN_MAZE_SIZE,
    "max_maze_size": MAX_MAZE_SIZE,
    "default_iterations": DEFAULT_ITERATIONS,
    "complexity_scale": COMPLEXITY_SCALE,
}


def normalize_algorithm_name(name):
    """Map algorithm spellings such as 'A*', 'a_star' or 'A-Star' to canonical names.

    Returns the canonical lowercase name ('dfs', 'bfs', 'astar', 'prim') or the
    lowercase cleaned string when unknown, or None when name is not a string.
    """
    if not isinstance(name, str):
        return None
    cleaned = (
        name.strip().lower()
        .replace("*", "star")
        .replace("_", "")
        .replace("-", "")
        .replace(" ", "")
    )
    return cleaned


def load_config(path=None):
    """Return a configuration dictionary.

    Defaults are returned when ``path`` is None. When a JSON file is given,
    its known keys override the defaults. Unreadable files fall back to the
    defaults instead of raising.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            if key in data:
                config[key] = data[key]
    return config
