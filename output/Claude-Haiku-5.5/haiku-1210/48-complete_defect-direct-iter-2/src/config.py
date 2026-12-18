"""Configuration constants and optional JSON configuration loading."""

import json
import os

WALL = 1
PATH = 0

# Four-connected neighbourhood as (row_delta, col_delta).
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_START_POINT = (0, 0)
DEFAULT_ITERATIONS = 3
DEFAULT_MAZE_DIR = "mazes"

# Weights used by the complexity score (each component is clipped to [0, 1]).
COMPLEXITY_WEIGHTS = {"path": 0.4, "branch": 0.3, "dead_end": 0.3}

# (upper bound of score, label); scores at or above the last bound are "expert".
DIFFICULTY_LEVELS = ((30.0, "easy"), (60.0, "medium"), (80.0, "hard"))
DEFAULT_DIFFICULTY = "expert"

DEFAULTS = {
    "default_maze_dir": DEFAULT_MAZE_DIR,
    "default_iterations": DEFAULT_ITERATIONS,
    "default_seed": None,
}


def load_config(path=None):
    """Return the configuration dictionary.

    If ``path`` is None the built-in defaults are returned. Otherwise the JSON
    file at ``path`` is read and its keys override the defaults.

    Raises:
        FileNotFoundError: if the given file does not exist.
        ValueError: if the file cannot be parsed as a JSON object.
    """
    config = dict(DEFAULTS)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid configuration file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
