"""Configuration management and shared constants for the maze project."""

import copy
import json
import os

# Cell encoding used across the whole project.
OPEN = 0
WALL = 1

# Orthogonal moves as (row_delta, col_delta).
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "default_maze_size": [21, 21],
    "default_algorithms": ["dfs", "bfs", "astar"],
    "default_iterations": 5,
    "random_seed": None,
    # Upper bounds (exclusive) of the complexity score for each difficulty level.
    "complexity_thresholds": {"easy": 25, "medium": 50, "hard": 75},
}


def get_default_config():
    """Return a deep copy of the default configuration dictionary."""
    return copy.deepcopy(DEFAULT_CONFIG)


def load_config(path=None):
    """Load configuration from a JSON file, merged over the defaults.

    If ``path`` is None, the file does not exist, or the file is not a valid
    JSON object, the default configuration is returned unchanged.
    """
    config = get_default_config()
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return config
    if isinstance(data, dict):
        for key, value in data.items():
            if key in config:
                config[key] = value
    return config


def save_config(config, path):
    """Save a configuration dictionary to a JSON file.

    Returns True on success, False if the file could not be written.
    """
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2)
        return True
    except (OSError, TypeError, ValueError):
        return False
