"""Configuration management for the maze project.

Holds project-wide constants and an optional JSON configuration loader.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

# Grid cell values: 0 is an open path, 1 is a wall.
PATH_VALUE = 0
WALL_VALUE = 1

# Smallest allowed maze dimension (a maze needs at least one cell).
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 2001

DEFAULT_START_POINT = [0, 0]
DEFAULT_ITERATIONS = 5

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")
ALGORITHM_ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}

MAZE_FILE_EXTENSION = ".npy"
MAZE_FILE_FORMAT_TAG = "maze-npy-v1"

# Complexity score thresholds: score below threshold maps to the label.
DIFFICULTY_THRESHOLDS = ((15.0, "easy"), (40.0, "medium"), (80.0, "hard"))
DIFFICULTY_EXPERT_LABEL = "expert"

DEFAULT_OUTPUT_DIR = os.path.join("evaluation", "outputs")
DISCONNECTED_MAZE_PATH = os.path.join("evaluation", "inputs", "disconnected_maze.npy")

DEFAULTS: Dict[str, Any] = {
    "default_start_point": list(DEFAULT_START_POINT),
    "default_iterations": DEFAULT_ITERATIONS,
    "output_dir": DEFAULT_OUTPUT_DIR,
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return the project configuration merged with optional JSON overrides.

    Only keys already present in DEFAULTS are accepted from the JSON file.
    A missing file or a None path yields the defaults.

    Raises:
        ValueError: If the file exists but does not contain a JSON object.
    """
    config = dict(DEFAULTS)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON configuration file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {path} must contain a JSON object")
    for key, value in data.items():
        if key in DEFAULTS:
            config[key] = value
    return config
