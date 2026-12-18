"""Configuration management for the maze project."""

import json
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EVALUATION_INPUTS_DIR = PROJECT_ROOT / "evaluation" / "inputs"

# Maze encoding: 0 = open path, 1 = wall
PATH_VALUE = 0
WALL_VALUE = 1

DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = 11
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001
DEFAULT_ITERATIONS = 5

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
    "prim": "prim",
}


def load_config(config_path: Optional[str] = None) -> Dict[str, Any]:
    """Return configuration values, optionally overridden by a JSON file.

    Unknown keys in the JSON file are ignored. If the file does not exist or
    cannot be parsed, a ValueError or FileNotFoundError is raised with a clear
    message.
    """
    config: Dict[str, Any] = {
        "default_maze_size": DEFAULT_MAZE_SIZE,
        "default_iterations": DEFAULT_ITERATIONS,
        "default_start_point": list(DEFAULT_START_POINT),
        "random_seed": None,
        "evaluation_inputs_dir": str(EVALUATION_INPUTS_DIR),
    }
    if config_path is None:
        return config

    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"configuration file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key in config:
        if key in data:
            config[key] = data[key]
    return config
