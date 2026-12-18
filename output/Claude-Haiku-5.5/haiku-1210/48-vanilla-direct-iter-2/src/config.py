"""Configuration management for the maze project.

Default values live in this module. Optional JSON configuration files can be
merged on top of the defaults with :func:`load_config`.
"""

import json
import os
from typing import Any, Dict, Optional

DEFAULT_DATA_DIR = os.path.join("evaluation", "inputs")
DISCONNECTED_MAZE_PATH = os.path.join(DEFAULT_DATA_DIR, "disconnected_maze.npy")

DEFAULT_MAZE_SIZE = (21, 21)
DEFAULT_START_POINT = [0, 0]
DEFAULT_GENERATOR = "dfs"
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 5
DEFAULT_WALL_REMOVAL_COUNT = 0

# Weights used by the maze complexity score.
COMPLEXITY_WEIGHTS = {
    "path_length": 0.5,
    "branch_points": 1.0,
    "dead_ends": 0.5,
    "open_cells": 0.05,
}

# (upper bound of score, label). Scores above the last bound are "Expert".
DIFFICULTY_THRESHOLDS = (
    (30.0, "Easy"),
    (80.0, "Medium"),
    (160.0, "Hard"),
)
DIFFICULTY_TOP_LABEL = "Expert"


def get_default_config() -> Dict[str, Any]:
    """Return a fresh copy of the default configuration."""
    return {
        "data_dir": DEFAULT_DATA_DIR,
        "disconnected_maze_path": DISCONNECTED_MAZE_PATH,
        "default_maze_size": list(DEFAULT_MAZE_SIZE),
        "default_start_point": list(DEFAULT_START_POINT),
        "default_generator": DEFAULT_GENERATOR,
        "supported_generators": list(SUPPORTED_GENERATORS),
        "supported_solvers": list(SUPPORTED_SOLVERS),
        "default_iterations": DEFAULT_ITERATIONS,
        "default_wall_removal_count": DEFAULT_WALL_REMOVAL_COUNT,
        "complexity_weights": dict(COMPLEXITY_WEIGHTS),
    }


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load configuration, merging an optional JSON file over the defaults.

    Unknown keys in the file are ignored. If the file cannot be read or parsed,
    the defaults are returned and the reason is stored under ``load_error``.
    """
    config = get_default_config()
    config["load_error"] = None
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
    except (OSError, ValueError) as exc:
        config["load_error"] = str(exc)
        return config
    for key in config:
        if key in data and key != "load_error":
            config[key] = data[key]
    return config
