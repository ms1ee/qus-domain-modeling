"""Configuration constants and optional JSON configuration loading."""

import json
import os

import numpy as np

MAZE_DTYPE = np.uint8
WALL_VALUE = 1
PATH_VALUE = 0

DEFAULT_START_POINT = (0, 0)
DEFAULT_ITERATIONS = 5
MAX_MAZE_DIMENSION = 2001

NPY_EXTENSION = ".npy"
METADATA_EXTENSION = ".json"

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Weights used by the complexity score (see PerformanceAnalyzer.evaluate_complexity).
COMPLEXITY_WEIGHTS = {
    "path_length": 0.4,
    "branch_points": 0.3,
    "dead_ends": 0.3,
    "open_cells": 0.1,
}

# (upper bound of score, label); scores at or above the last bound are "Very Hard".
DIFFICULTY_THRESHOLDS = ((30.0, "Easy"), (80.0, "Medium"), (160.0, "Hard"))
VERY_HARD_LABEL = "Very Hard"

_DEFAULTS = {
    "default_iterations": DEFAULT_ITERATIONS,
    "max_maze_dimension": MAX_MAZE_DIMENSION,
}


def load_config(path=None):
    """Load configuration overrides from a JSON file.

    Returns a dictionary containing the default settings updated with values
    found in the file. A missing file yields the defaults. Invalid JSON or a
    non-object document raises ValueError.
    """
    config = dict(_DEFAULTS)
    if path is None or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON configuration file: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key in _DEFAULTS:
        if key in data:
            config[key] = data[key]
    return config
