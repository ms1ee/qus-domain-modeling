"""Configuration management for the maze project.

Holds project-wide constants (cell encoding, supported algorithms, default
sizes, file locations, scoring weights) and an optional JSON configuration
loader.
"""

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Optional, Union

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Cell encoding used by every maze matrix in the project.
PATH_VALUE = 0  # open / passable cell
WALL_VALUE = 1  # wall cell

# Maze size limits. Even dimensions are rounded up to odd so that the cell
# grid (cells at even indices) is complete.
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001
DEFAULT_MAZE_SIZE = 21

DEFAULT_START_POINT = [0, 0]

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
MIN_COMPARISON_ALGORITHMS = 2
DEFAULT_ITERATIONS = 3

DEFAULT_DATA_DIR = PROJECT_ROOT / "data" / "mazes"
EVALUATION_INPUT_DIR = PROJECT_ROOT / "evaluation" / "inputs"
DISCONNECTED_MAZE_PATH = EVALUATION_INPUT_DIR / "disconnected_maze.npy"

MAZE_FILE_SUFFIX = ".npy"
METADATA_FILE_SUFFIX = ".json"

DEFAULT_COMPLEXITY_WEIGHTS: Dict[str, float] = {
    "path_length": 0.4,
    "branch_points": 0.3,
    "dead_ends": 0.3,
}

# (upper bound of score, label); the last bound is open-ended.
DIFFICULTY_LEVELS = (
    (25.0, "Easy"),
    (50.0, "Medium"),
    (75.0, "Hard"),
    (float("inf"), "Expert"),
)

DEFAULT_CONFIG: Dict[str, Any] = {
    "maze_size": DEFAULT_MAZE_SIZE,
    "iterations": DEFAULT_ITERATIONS,
    "data_dir": str(DEFAULT_DATA_DIR),
}


def load_config(config_path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """Return the configuration dictionary, optionally overridden by a JSON file.

    Only keys already present in DEFAULT_CONFIG are accepted from the file.
    A missing file falls back to the defaults.

    Raises:
        ValueError: If the file exists but is not a valid JSON object.
    """
    config = deepcopy(DEFAULT_CONFIG)
    if config_path is None:
        return config

    path = Path(config_path)
    if not path.exists():
        return config

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read configuration file {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Configuration file {path} must contain a JSON object")

    for key, value in data.items():
        if key in config:
            config[key] = value
    return config
