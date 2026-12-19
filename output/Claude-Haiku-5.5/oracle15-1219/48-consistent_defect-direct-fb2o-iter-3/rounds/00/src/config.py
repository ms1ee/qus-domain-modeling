"""Configuration management for the maze problem project.

Maze encoding: 0 denotes a path cell, 1 denotes a wall cell.
Coordinates are always [row, column].
"""

import json
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent

PATH_VALUE = 0
WALL_VALUE = 1

MIN_MAZE_DIMENSION = 3

DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_COMPARE_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 5

MAZE_FILE_EXTENSIONS = (".json", ".npy")
DISCONNECTED_MAZE_RELPATH = "evaluation/inputs/disconnected_maze.npy"

# (minimum score, difficulty label), checked in order.
DIFFICULTY_THRESHOLDS = ((20.0, "hard"), (10.0, "medium"), (0.0, "easy"))

_DEFAULTS: Dict[str, Any] = {
    "min_maze_dimension": MIN_MAZE_DIMENSION,
    "default_iterations": DEFAULT_ITERATIONS,
    "compare_algorithms": list(DEFAULT_COMPARE_ALGORITHMS),
    "disconnected_maze_relpath": DISCONNECTED_MAZE_RELPATH,
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return configuration values, merging an optional JSON file over defaults.

    Invalid or unreadable files fall back to the defaults instead of raising.
    """
    config = dict(_DEFAULTS)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            config.update(data)
    except (OSError, ValueError):
        pass
    return config
