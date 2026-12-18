"""Configuration management for the maze project.

Holds shared constants (cell encoding, neighbourhood definitions, supported
algorithm names) and helpers to load and save JSON configuration files.
"""

import json
from copy import deepcopy

# Cell encoding used by every maze matrix in the project.
PATH = 0  # open cell
WALL = 1  # wall cell

# 4-connected neighbourhood used by solvers and connectivity checks.
DIRECTIONS_4 = ((-1, 0), (1, 0), (0, -1), (0, 1))

# Two-cell steps used by maze generators (cells live on even coordinates).
CELL_STEP_DIRECTIONS = ((-2, 0), (2, 0), (0, -2), (0, 2))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_COMPARISON_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_CONFIG = {
    "default_maze_size": 21,
    "default_iterations": 3,
    "random_seed": None,
    "default_save_directory": "output",
}


def load_config(path=None):
    """Return a configuration dictionary.

    Values from the JSON file at ``path`` override the defaults. If ``path`` is
    None, missing, unreadable or not a JSON object, the defaults are returned
    (the function never raises).
    """
    config = deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return config
    if isinstance(data, dict):
        for key, value in data.items():
            config[key] = value
    return config


def save_config(config, path):
    """Save a configuration dictionary as JSON.

    Returns a dict with ``success`` (bool), ``path`` and ``error`` keys.
    """
    if not isinstance(config, dict):
        return {"success": False, "path": None,
                "error": "config must be a dictionary"}
    try:
        text = json.dumps(config, indent=2)
    except (TypeError, ValueError) as exc:
        return {"success": False, "path": None,
                "error": f"config is not JSON serializable: {exc}"}
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    except OSError as exc:
        return {"success": False, "path": None,
                "error": f"could not write config file: {exc}"}
    return {"success": True, "path": str(path), "error": None}
