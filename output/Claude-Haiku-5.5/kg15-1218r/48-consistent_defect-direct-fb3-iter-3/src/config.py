"""Configuration constants and loader for the maze project."""

import copy
import json
import os

PATH_VALUE = 0
WALL_VALUE = 1

DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 5
DEFAULT_SAVE_DIR = "outputs"

# Complexity score thresholds: score >= threshold maps to the given level.
COMPLEXITY_DIFFICULTY_THRESHOLDS = ((10.0, "Easy"), (5.0, "Medium"))
COMPLEXITY_DEFAULT_DIFFICULTY = "Hard"

# A* is considered clearly better than BFS when it explores at most this fraction of BFS nodes.
ASTAR_ADVANTAGE_RATIO = 0.8

DEFAULT_CONFIG = {
    "dfs_default_start": list(DFS_DEFAULT_START),
    "prim_default_start": list(PRIM_DEFAULT_START),
    "default_iterations": DEFAULT_ITERATIONS,
    "default_save_dir": DEFAULT_SAVE_DIR,
    "astar_advantage_ratio": ASTAR_ADVANTAGE_RATIO,
}


def load_config(path=None):
    """Return configuration dictionary, optionally overridden by a JSON file.

    Unknown keys in the JSON file are ignored. A missing or unreadable file
    yields the default configuration.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            overrides = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return config
    if isinstance(overrides, dict):
        for key in config:
            if key in overrides:
                config[key] = overrides[key]
    return config
