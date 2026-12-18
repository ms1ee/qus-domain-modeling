"""Configuration constants and optional JSON configuration loading."""

import json
from typing import Any, Dict, Optional, Tuple

DEFAULT_START_POINT: Tuple[int, int] = (0, 0)
SUPPORTED_GENERATORS: Tuple[str, ...] = ("dfs", "prim")
SUPPORTED_SOLVERS: Tuple[str, ...] = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS: int = 5
MAX_MAZE_CELLS: int = 250000

PATH_VALUE: int = 0
WALL_VALUE: int = 1

MAZE_FILE_EXTENSION: str = ".npy"
METADATA_FILE_EXTENSION: str = ".json"

# Weights used by the maze complexity score.
COMPLEXITY_WEIGHTS: Dict[str, float] = {
    "path_length": 0.5,
    "branch_points": 0.3,
    "dead_ends": 0.2,
    "open_cells": 0.05,
}

# (upper bound of score, label); scores at or above the last bound are "expert".
DIFFICULTY_THRESHOLDS: Tuple[Tuple[float, str], ...] = (
    (30.0, "easy"),
    (100.0, "medium"),
    (250.0, "hard"),
)


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return the effective configuration.

    Values from the optional JSON file override defaults for the keys
    ``default_iterations`` and ``max_maze_cells``. Missing or unreadable files
    silently fall back to the defaults.
    """
    settings: Dict[str, Any] = {
        "default_iterations": DEFAULT_ITERATIONS,
        "max_maze_cells": MAX_MAZE_CELLS,
        "supported_generators": list(SUPPORTED_GENERATORS),
        "supported_solvers": list(SUPPORTED_SOLVERS),
        "maze_file_extension": MAZE_FILE_EXTENSION,
        "metadata_file_extension": METADATA_FILE_EXTENSION,
    }
    if path is None:
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return settings
    if not isinstance(data, dict):
        return settings
    iterations = data.get("default_iterations")
    if isinstance(iterations, int) and not isinstance(iterations, bool) and iterations > 0:
        settings["default_iterations"] = iterations
    max_cells = data.get("max_maze_cells")
    if isinstance(max_cells, int) and not isinstance(max_cells, bool) and max_cells > 0:
        settings["max_maze_cells"] = max_cells
    return settings
