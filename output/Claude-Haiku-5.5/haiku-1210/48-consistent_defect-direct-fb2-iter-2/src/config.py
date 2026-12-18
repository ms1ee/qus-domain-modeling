"""Configuration management for the maze problem system.

Holds the project-wide constants used by the generators, solvers, validator,
data manager and performance analyzer. Settings can also be read from a JSON
file with :func:`load_config`.
"""

import json
import os

# Matrix cell values: 1 is a wall, 0 is a path.
WALL_VALUE = 1
PATH_VALUE = 0

# Allowed maze dimensions (rows and columns).
MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 2001

# Default starting coordinates ([row, column]) for each generator.
DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")

# Number of repeated runs used when comparing algorithms.
DEFAULT_ITERATIONS = 5

# Weights of the complexity score (both terms are fractions in [0, 1]).
COMPLEXITY_WEIGHTS = {"path_fraction": 0.6, "junction_density": 0.4}

# (upper bound of score, label). Scores at or above the last bound are "expert".
DIFFICULTY_THRESHOLDS = ((15.0, "easy"), (25.0, "medium"), (35.0, "hard"))
EXPERT_LABEL = "expert"

# Supported file extensions for data management.
SAVE_EXTENSION = ".json"
LOAD_EXTENSIONS = (".npy", ".json")


def load_config(path):
    """Read configuration overrides from a JSON file.

    Args:
        path: Path to a JSON file containing a JSON object.

    Returns:
        dict: The parsed configuration mapping.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is not valid JSON or is not a JSON object.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        try:
            data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in configuration file: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    return data
