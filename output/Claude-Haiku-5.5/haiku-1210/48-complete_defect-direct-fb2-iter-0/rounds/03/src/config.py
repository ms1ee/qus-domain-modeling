"""Configuration management for the maze project.

Default settings live in this module. Optional overrides can be provided in a
JSON configuration file via :func:`load_config`.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, Optional, Union

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
OUTPUT_DIR: Path = PROJECT_ROOT / "output"
EVALUATION_INPUT_DIR: Path = PROJECT_ROOT / "evaluation" / "inputs"
DISCONNECTED_MAZE_PATH: Path = EVALUATION_INPUT_DIR / "disconnected_maze.npy"
DEFAULT_CONFIG_PATH: Path = PROJECT_ROOT / "config.json"

# Maze grid values: 0 = open passage, 1 = wall
OPEN_VALUE: int = 0
WALL_VALUE: int = 1

# Generation settings
MIN_MAZE_SIZE: int = 3
DEFAULT_START_POINT = (0, 0)
SUPPORTED_GENERATORS = ("dfs", "prim")

# Solver settings
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Performance analysis settings
DEFAULT_ITERATIONS: int = 5
DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

# Complexity difficulty thresholds: (upper bound of score, label)
DIFFICULTY_THRESHOLDS = (
    (25.0, "easy"),
    (50.0, "medium"),
    (75.0, "hard"),
)
DIFFICULTY_EXPERT_LABEL: str = "expert"

DEFAULT_SETTINGS: Dict[str, Any] = {
    "min_maze_size": MIN_MAZE_SIZE,
    "default_start_point": [0, 0],
    "default_iterations": DEFAULT_ITERATIONS,
    "default_algorithms": list(DEFAULT_ALGORITHMS),
    "output_dir": str(OUTPUT_DIR),
}


def load_config(path: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    """Load configuration settings, merging an optional JSON file over the defaults.

    Args:
        path: Path to a JSON configuration file. Defaults to ``config.json`` in
            the project root. A missing file is not an error; defaults are returned.

    Returns:
        A dictionary of configuration settings.

    Raises:
        ValueError: If the file exists but cannot be read or does not contain a JSON object.
    """
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    if not config_path.exists():
        return settings
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise ValueError(f"could not read configuration file {config_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"configuration file {config_path} must contain a JSON object")
    settings.update(data)
    return settings
