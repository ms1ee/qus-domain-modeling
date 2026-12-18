"""Configuration management for the maze project.

Holds shared constants and an optional JSON-based configuration loader.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional

OPEN_VALUE = 0
WALL_VALUE = 1

DEFAULT_START_POINT = (0, 0)

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000

MAZE_EXTENSION = ".npy"
METADATA_EXTENSION = ".json"

# Reference ratio used to normalise complexity components to [0, 1].
COMPLEXITY_REFERENCE_RATIO = 0.25

# (upper bound of score, label); scores at or above the last bound are "expert".
DIFFICULTY_THRESHOLDS = ((25.0, "easy"), (50.0, "medium"), (75.0, "hard"))


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Return configuration values, optionally overridden by a JSON file.

    Args:
        path: Optional path to a JSON object with configuration overrides.

    Returns:
        Dictionary of configuration values.

    Raises:
        FileNotFoundError: If ``path`` is given but does not exist.
        ValueError: If the JSON file does not contain an object.
    """
    config: Dict[str, Any] = {
        "open_value": OPEN_VALUE,
        "wall_value": WALL_VALUE,
        "default_start_point": list(DEFAULT_START_POINT),
        "default_iterations": DEFAULT_ITERATIONS,
        "max_iterations": MAX_ITERATIONS,
        "maze_extension": MAZE_EXTENSION,
        "metadata_extension": METADATA_EXTENSION,
    }
    if path is None:
        return config
    if not os.path.exists(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"configuration file is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
