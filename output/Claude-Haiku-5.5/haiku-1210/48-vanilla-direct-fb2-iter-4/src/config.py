"""Configuration management for the maze project.

Holds default constants shared by the generators, solvers, validator,
data manager and performance analyzer, and loads optional JSON overrides.
"""

import json
import os

# Four-connected movement: up, down, left, right (row, column)
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

# Smallest allowed maze dimension (after normalisation)
MIN_MAZE_DIMENSION = 3

# Default starting coordinate for maze generation ([row, column])
DEFAULT_START_POINT = [0, 0]

# Default number of timing iterations for performance comparison
DEFAULT_ITERATIONS = 3

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Suffix of the JSON sidecar file that stores maze metadata next to a .npy file
METADATA_SUFFIX = ".meta.json"

# Weights used by the complexity score
COMPLEXITY_WEIGHTS = {
    "path_length": 1.0,
    "branch_points": 2.0,
    "dead_ends": 1.0,
    "open_cells": 0.1,
}

# (upper bound of score, label). Scores above the last bound are "expert".
DIFFICULTY_THRESHOLDS = (
    (100.0, "easy"),
    (250.0, "medium"),
    (500.0, "hard"),
)


def get_default_config():
    """Return a fresh dictionary containing all default settings."""
    return {
        "directions": [list(d) for d in DIRECTIONS],
        "min_maze_dimension": MIN_MAZE_DIMENSION,
        "default_start_point": list(DEFAULT_START_POINT),
        "default_iterations": DEFAULT_ITERATIONS,
        "supported_generators": list(SUPPORTED_GENERATORS),
        "supported_solvers": list(SUPPORTED_SOLVERS),
        "metadata_suffix": METADATA_SUFFIX,
        "complexity_weights": dict(COMPLEXITY_WEIGHTS),
        "difficulty_thresholds": [[bound, label] for bound, label in DIFFICULTY_THRESHOLDS],
    }


def load_config(path=None):
    """Load configuration overrides from a JSON file.

    Args:
        path: optional path to a JSON object. When None, defaults are returned.

    Returns:
        dict with all configuration keys (defaults merged with file values).

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the file is not valid JSON or not a JSON object.
    """
    config = get_default_config()
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
