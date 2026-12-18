"""Configuration management for the maze project.

Holds default constants shared by all modules and an optional JSON-based
configuration loader.
"""

import json
import os
from copy import deepcopy

# Cell encoding used by every maze matrix in the project.
PASSAGE = 0
WALL = 1

# Supported algorithm names.
GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

# Defaults.
DEFAULT_START_POINT = (0, 0)
DEFAULT_ITERATIONS = 3
MAX_MAZE_CELLS = 10_000_000
METADATA_SUFFIX = ".json"
MAZE_FILE_SUFFIX = ".npy"

# Difficulty thresholds: (upper bound of complexity score, label).
DIFFICULTY_LEVELS = (
    (25.0, "Easy"),
    (50.0, "Medium"),
    (75.0, "Hard"),
    (float("inf"), "Expert"),
)

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "default_iterations": DEFAULT_ITERATIONS,
    "max_maze_cells": MAX_MAZE_CELLS,
    "metadata_suffix": METADATA_SUFFIX,
}

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config(path=None):
    """Return the effective configuration.

    Args:
        path: Optional path to a JSON file whose keys override the defaults.

    Returns:
        dict: Merged configuration dictionary.

    Raises:
        ValueError: If the configuration file cannot be read or parsed.
    """
    config = deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            overrides = json.load(handle)
    except OSError as exc:
        raise ValueError(f"cannot read configuration file {path!r}: {exc}") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file {path!r} is not valid JSON: {exc}") from None
    if not isinstance(overrides, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(overrides)
    return config
