"""Configuration management for the maze project.

Holds project-wide constants (cell values, size limits, supported algorithm
names, complexity thresholds) and loads optional JSON configuration files.
"""

import copy
import json
import os

PATH_VALUE = 0
WALL_VALUE = 1
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 2001
DEFAULT_START_POINT = [0, 0]

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# (upper bound of complexity score, difficulty label); scores at or above the
# last bound are labelled EXPERT_LEVEL.
COMPLEXITY_THRESHOLDS = ((60.0, "easy"), (150.0, "medium"), (300.0, "hard"))
EXPERT_LEVEL = "expert"

DEFAULT_SETTINGS = {
    "default_size": [21, 21],
    "default_start_point": [0, 0],
    "random_seed": None,
    "default_iterations": 3,
    "default_algorithms": ["dfs", "bfs", "astar"],
}


def load_settings(file_path=None):
    """Return project settings, optionally overridden by a JSON file.

    Args:
        file_path: Optional path to a JSON object with setting overrides.

    Returns:
        dict with all settings (defaults merged with file contents).

    Raises:
        FileNotFoundError: If file_path is given but does not exist.
        ValueError: If the file is not a valid JSON object.
    """
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    if file_path is None:
        return settings
    if not isinstance(file_path, str) or not os.path.isfile(file_path):
        raise FileNotFoundError(f"configuration file not found: {file_path!r}")
    with open(file_path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in configuration file: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    settings.update(data)
    return settings
