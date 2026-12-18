"""Project configuration defaults and JSON configuration helpers.

Maze convention: 0 = open passage, 1 = wall. Coordinates use [row, column].
"""

import copy
import json
from pathlib import Path
from typing import Any, Dict, Union

OPEN_VALUE = 0
WALL_VALUE = 1
MIN_MAZE_DIMENSION = 3
DEFAULT_START_POINT = (0, 0)
DEFAULT_ITERATIONS = 5

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DIFFICULTY_THRESHOLDS = (
    (30.0, "Easy"),
    (50.0, "Medium"),
    (70.0, "Hard"),
)
DIFFICULTY_TOP_LEVEL = "Expert"

DEFAULT_CONFIG: Dict[str, Any] = {
    "maze": {
        "min_dimension": MIN_MAZE_DIMENSION,
        "default_start_point": list(DEFAULT_START_POINT),
    },
    "performance": {
        "iterations": DEFAULT_ITERATIONS,
    },
    "data": {
        "save_dir": "data/mazes",
    },
}


def load_config(path: Union[str, Path]) -> Dict[str, Any]:
    """Load a JSON configuration file, merged over the defaults.

    Raises:
        FileNotFoundError: if the file does not exist.
        ValueError: if the file is not valid JSON or not a JSON object.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {file_path}")
    try:
        with open(file_path, "r", encoding="utf-8") as fh:
            loaded = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Configuration file is not valid JSON: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError("Configuration file must contain a JSON object")

    merged = copy.deepcopy(DEFAULT_CONFIG)
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged


def save_config(config: Dict[str, Any], path: Union[str, Path]) -> None:
    """Save a configuration dictionary as JSON."""
    if not isinstance(config, dict):
        raise TypeError("config must be a dictionary")
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2)
