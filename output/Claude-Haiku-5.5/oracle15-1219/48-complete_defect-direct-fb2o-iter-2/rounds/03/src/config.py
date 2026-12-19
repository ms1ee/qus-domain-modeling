"""Configuration management for the maze project.

Holds shared constants (cell values, directions, supported algorithms) and a
helper that loads optional JSON configuration overrides.
"""

import copy
import json

# Cell values used across the project: 0 is an open path, 1 is a wall.
WALL = 1
PATH = 0

# Four-connected neighbourhood as (row, column) offsets.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_START_POINT = (0, 0)
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
DEFAULT_DATA_DIR = "outputs"

# (upper bound of score, label). Scores at or above the last bound are "Expert".
DIFFICULTY_LEVELS = ((25.0, "Easy"), (50.0, "Medium"), (75.0, "Hard"))
EXPERT_LABEL = "Expert"

DEFAULT_CONFIG = {
    "generator": {"default_algorithm": "dfs", "seed": None},
    "performance": {
        "iterations": DEFAULT_ITERATIONS,
        "algorithms": list(SUPPORTED_SOLVERS),
    },
    "data": {"save_dir": DEFAULT_DATA_DIR},
}


def load_config(path=None):
    """Return the configuration dictionary.

    Without a path the defaults are returned. With a JSON file path, its
    sections are merged over the defaults.

    Raises:
        ValueError: if the file is missing, unreadable, or not a JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except FileNotFoundError as exc:
        raise ValueError(f"config file not found: {path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid config file {path}: {exc}") from exc
    if not isinstance(user_config, dict):
        raise ValueError("config file must contain a JSON object")
    for section, values in user_config.items():
        if isinstance(config.get(section), dict) and isinstance(values, dict):
            config[section].update(values)
        else:
            config[section] = values
    return config
