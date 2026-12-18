"""Configuration management for the maze project.

Holds shared constants (cell values, default sizes, supported algorithm
names, file locations) and a small JSON configuration loader.
"""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Maze cell encoding: 0 = open path, 1 = wall.
WALL_VALUE = 1
PATH_VALUE = 0

MIN_MAZE_SIZE = 3
DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = 21

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

# Accepted spellings for solver names mapped to canonical names.
SOLVER_ALIASES = {
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
    "a": "astar",
}

DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000

# Row/column offsets for 4-connected movement: up, down, left, right.
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))

MAZE_FORMAT_VERSION = "maze-npy-v1"

# Reference number of open cells used to normalise the size term of the
# complexity score (a maze with this many open cells scores the maximum size term).
COMPLEXITY_SIZE_REFERENCE = 10000
# (upper score bound exclusive, label); anything above the last bound is "Expert".
COMPLEXITY_DIFFICULTY_LEVELS = (
    (35.0, "Easy"),
    (55.0, "Medium"),
    (75.0, "Hard"),
)
COMPLEXITY_TOP_LEVEL = "Expert"

DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data", "mazes")
DISCONNECTED_MAZE_PATH = os.path.join(
    PROJECT_ROOT, "evaluation", "inputs", "disconnected_maze.npy"
)

DEFAULT_CONFIG = {
    "maze_size": DEFAULT_MAZE_SIZE,
    "default_generator": "dfs",
    "default_solver": "astar",
    "iterations": DEFAULT_ITERATIONS,
    "data_dir": DEFAULT_DATA_DIR,
}


def normalize_solver_name(name):
    """Return the canonical solver name ("dfs", "bfs", "astar") or None.

    Matching is case-insensitive and ignores surrounding whitespace and
    internal spaces; common aliases such as "A*" are accepted.
    """
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace(" ", "")
    key = SOLVER_ALIASES.get(key, key)
    return key if key in SUPPORTED_SOLVERS else None


def load_config(path=None):
    """Return a configuration dictionary.

    Defaults are returned when ``path`` is None or the file does not exist.
    A JSON object stored in the file overrides the default keys.

    Raises:
        ValueError: if the file exists but cannot be parsed or is not a JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
