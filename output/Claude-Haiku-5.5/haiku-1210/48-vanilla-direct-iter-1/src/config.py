"""Configuration management for the maze project."""

import json
import os

WALL_VALUE = 1
PATH_VALUE = 0

DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = (21, 21)
DEFAULT_ITERATIONS = 3

# Four-neighbourhood as (row_delta, col_delta): up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")

MAZE_FILE_SUFFIX = ".npy"
METADATA_FILE_SUFFIX = ".json"

# (upper bound of complexity score, label); scores at or above the last bound are "expert".
DIFFICULTY_THRESHOLDS = ((30.0, "easy"), (60.0, "medium"), (120.0, "hard"))
EXPERT_LABEL = "expert"


def load_config(path=None):
    """Return the project configuration, optionally overridden by a JSON file.

    Args:
        path: Optional path to a JSON file whose keys override defaults.

    Returns:
        dict with configuration values.

    Raises:
        ValueError: If the JSON file cannot be parsed or is not an object.
    """
    config = {
        "default_start_point": list(DEFAULT_START_POINT),
        "default_maze_size": list(DEFAULT_MAZE_SIZE),
        "default_iterations": DEFAULT_ITERATIONS,
        "generation_algorithms": list(GENERATION_ALGORITHMS),
        "solving_algorithms": list(SOLVING_ALGORITHMS),
    }
    if path is None:
        return config
    if not os.path.isfile(path):
        raise ValueError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            overrides = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot parse configuration file {path}: {exc}") from exc
    if not isinstance(overrides, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(overrides)
    return config
