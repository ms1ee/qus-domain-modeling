"""Configuration management for the maze project.

Module-level constants hold the project-wide defaults. ``load_config`` merges
optional JSON overrides from disk on top of ``DEFAULTS``.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

# Cell values used throughout the project.
WALL = 1
PATH = 0

# Coordinates are always [row, column].
DEFAULT_START_POINT = (0, 0)

# Smallest maze dimension that can hold at least one carved cell and its walls.
MIN_MAZE_SIZE = 3

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3

# Up, down, left, right.
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))

# (upper bound of complexity score, label). Scores are in [0, 100].
DIFFICULTY_LEVELS = (
    (25.0, "Easy"),
    (50.0, "Medium"),
    (75.0, "Hard"),
    (float("inf"), "Expert"),
)

MATRIX_EXTENSION = ".npy"
METADATA_SUFFIX = ".meta.json"

DEFAULTS: Dict[str, Any] = {
    "min_maze_size": MIN_MAZE_SIZE,
    "default_iterations": DEFAULT_ITERATIONS,
    "default_save_dir": "output",
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return the configuration dictionary.

    Args:
        path: Optional path to a JSON file with overrides. When omitted, the
            built-in defaults are returned.

    Returns:
        A new dictionary containing the defaults overridden by the JSON file.

    Raises:
        FileNotFoundError: If ``path`` is given but does not exist.
        ValueError: If the file is not valid JSON or does not contain an object.
    """
    config: Dict[str, Any] = dict(DEFAULTS)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            overrides = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file is not valid JSON: {exc}") from exc
    if not isinstance(overrides, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(overrides)
    return config
