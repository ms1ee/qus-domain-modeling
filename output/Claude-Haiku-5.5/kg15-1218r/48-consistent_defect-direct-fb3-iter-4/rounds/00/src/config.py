"""Configuration management for the maze project.

Holds project-wide constants and an optional JSON-based override loader.
Matrix convention used throughout the project: 0 = path (open cell), 1 = wall.
"""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PATH_VALUE = 0
WALL_VALUE = 1

MAX_MAZE_DIMENSION = 2000
DEFAULT_MAZE_SIZE = 21
DEFAULT_DFS_START = (0, 0)
DEFAULT_PRIM_START = (1, 1)
DEFAULT_ITERATIONS = 3

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

# (minimum complexity score, label), evaluated from highest to lowest
DIFFICULTY_THRESHOLDS = ((25.0, "Hard"), (12.0, "Medium"), (0.0, "Easy"))

EVALUATION_INPUT_DIR = os.path.join(PROJECT_ROOT, "evaluation", "inputs")
DISCONNECTED_MAZE_FILE = os.path.join(EVALUATION_INPUT_DIR, "disconnected_maze.npy")

DEFAULTS = {
    "max_maze_dimension": MAX_MAZE_DIMENSION,
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "default_dfs_start": list(DEFAULT_DFS_START),
    "default_prim_start": list(DEFAULT_PRIM_START),
    "default_iterations": DEFAULT_ITERATIONS,
    "difficulty_thresholds": [list(item) for item in DIFFICULTY_THRESHOLDS],
}


def load_config(json_path=None):
    """Return a configuration dictionary, optionally overridden by a JSON file.

    Unknown keys in the JSON file are ignored. Raises ValueError when the
    file does not contain a JSON object.
    """
    config = copy.deepcopy(DEFAULTS)
    if json_path is None:
        return config
    with open(json_path, "r", encoding="utf-8") as handle:
        overrides = json.load(handle)
    if not isinstance(overrides, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key in DEFAULTS:
        if key in overrides:
            config[key] = overrides[key]
    return config
