"""Configuration management for the maze project."""

import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WALL_VALUE = 1
PATH_VALUE = 0

DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = 21
MIN_MAZE_SIZE = 1
MAX_MAZE_SIZE = 1001

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")
ALGORITHM_ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}

DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000

MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"
FORMAT_VERSION = 1

COMPLEXITY_WEIGHTS = {"size": 50.0, "path": 25.0, "branch": 25.0}
COMPLEXITY_SIZE_REFERENCE = 450.0
BRANCH_RATIO_SCALE = 4.0
DIFFICULTY_LEVELS = (("Easy", 20.0), ("Medium", 40.0), ("Hard", 60.0))
DIFFICULTY_TOP_LEVEL = "Expert"

DISCONNECTED_TEST_MAZE = os.path.join(PROJECT_ROOT, "evaluation", "inputs", "disconnected_maze.npy")


def load_config(path=None):
    """Return runtime settings, optionally overridden by a JSON file.

    Args:
        path: Optional path to a JSON object with any of the recognised keys.

    Returns:
        dict with keys default_maze_size, default_iterations, default_start_point.

    Raises:
        FileNotFoundError: If a path is given but does not exist.
        ValueError: If the JSON content is not an object.
    """
    settings = {
        "default_maze_size": DEFAULT_MAZE_SIZE,
        "default_iterations": DEFAULT_ITERATIONS,
        "default_start_point": list(DEFAULT_START_POINT),
    }
    if path is None:
        return settings
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key in settings:
        if key in data:
            settings[key] = data[key]
    return settings
