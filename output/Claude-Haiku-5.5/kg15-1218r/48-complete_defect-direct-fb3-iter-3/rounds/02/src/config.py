"""Configuration constants and JSON configuration management for the maze project."""

import copy
import json
import os

# Cell values used throughout the project: 0 is an open path, 1 is a wall.
PATH = 0
WALL = 1

# Default start point used when none is given (matrix coordinates, [row, column]).
DEFAULT_START_POINT = [0, 0]

# Maze dimension limits (matrix dimensions; even values are rounded up to odd).
MIN_MAZE_DIMENSION = 3
MAX_MAZE_DIMENSION = 2001

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
DEFAULT_SAVE_DIRECTORY = os.path.join("outputs", "mazes")
EVALUATION_DISCONNECTED_MAZE = os.path.join("evaluation", "inputs", "disconnected_maze.npy")

# Weights used by the complexity score (they sum to 1.0).
COMPLEXITY_WEIGHTS = {"path": 0.5, "branch": 0.25, "dead_end": 0.25}

# (upper bound of score, label); the first matching bound is used.
DIFFICULTY_LEVELS = (
    (25.0, "easy"),
    (50.0, "medium"),
    (75.0, "hard"),
    (float("inf"), "expert"),
)

DEFAULT_CONFIG = {
    "generator": "dfs",
    "solver": "astar",
    "maze_size": 21,
    "iterations": DEFAULT_ITERATIONS,
    "seed": None,
    "save_directory": DEFAULT_SAVE_DIRECTORY,
}


def load_config(path=None):
    """Load configuration from a JSON file, merged over the defaults.

    A missing file or a path of None returns the defaults.
    Raises ValueError with a clear message if the JSON content is invalid.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file '{path}' must contain a JSON object")
    config.update(data)
    return config


def save_config(config, path):
    """Save a configuration dictionary as JSON. Returns True on success, False otherwise."""
    if not isinstance(config, dict):
        return False
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, default=str)
    except OSError:
        return False
    return True
