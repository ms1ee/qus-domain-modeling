"""Configuration management for the maze project.

Holds shared constants, algorithm-name normalization and JSON configuration
loading/saving helpers.
"""

import copy
import json
import os

WALL = 1
PATH = 0

DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = [21, 21]
MIN_MAZE_DIMENSION = 3
MAX_MAZE_DIMENSION = 2001

DEFAULT_ITERATIONS = 5
MAX_ITERATIONS = 1000
DEFAULT_WALL_REMOVAL_COUNT = 10

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "prim": "prim",
}

DEFAULT_EVALUATION_INPUT = os.path.join("evaluation", "inputs", "disconnected_maze.npy")

COMPLEXITY_WEIGHTS = {"path": 0.4, "branch": 0.3, "dead_end": 0.3}
COMPLEXITY_SCALE = {"path": 2.0, "branch": 5.0, "dead_end": 5.0}

# (upper bound of score, difficulty label); scores at or above the last bound are "Expert"
DIFFICULTY_LEVELS = ((30.0, "Easy"), (55.0, "Medium"), (75.0, "Hard"))
DIFFICULTY_EXPERT = "Expert"

DEFAULT_CONFIG = {
    "maze": {"default_size": list(DEFAULT_MAZE_SIZE), "default_start": list(DEFAULT_START_POINT)},
    "performance": {"iterations": DEFAULT_ITERATIONS},
    "wall_removal": {"wall_count": DEFAULT_WALL_REMOVAL_COUNT},
    "seed": None,
}


def normalize_algorithm_name(name):
    """Return the canonical algorithm key ("dfs", "bfs", "astar", "prim") or None."""
    if not isinstance(name, str):
        return None
    return ALGORITHM_ALIASES.get(name.strip().lower())


def load_config(path=None):
    """Load configuration from a JSON file, merged over the defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        dict with configuration values.

    Raises:
        ValueError: If the JSON file cannot be parsed or is not an object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file '{path}': {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(loaded)
    return config


def save_config(config, path):
    """Save configuration dictionary to a JSON file.

    Returns:
        dict with keys "success", "path" and "error".
    """
    if not isinstance(config, dict):
        return {"success": False, "path": None, "error": "configuration must be a dict"}
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, default=str)
    except OSError as exc:
        return {"success": False, "path": None, "error": f"cannot write configuration: {exc}"}
    return {"success": True, "path": path, "error": None}
