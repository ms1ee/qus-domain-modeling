"""Configuration constants and JSON configuration loading for the maze project."""

import copy
import json
import os
from typing import Any, Dict, Optional

WALL = 1
PATH = 0
MAZE_DTYPE = "uint8"
DEFAULT_START_POINT = [0, 0]
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
EVALUATION_INPUT_DIR = os.path.join("evaluation", "inputs")
DISCONNECTED_MAZE_FILE = os.path.join(EVALUATION_INPUT_DIR, "disconnected_maze.npy")

DEFAULT_CONFIG: Dict[str, Any] = {
    "default_generator": "dfs",
    "default_solver": "astar",
    "default_iterations": DEFAULT_ITERATIONS,
    "max_maze_size": MAX_MAZE_SIZE,
    "wall_removal_default": 10,
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return configuration merged over defaults.

    Raises ValueError if the file cannot be read or does not contain a JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
