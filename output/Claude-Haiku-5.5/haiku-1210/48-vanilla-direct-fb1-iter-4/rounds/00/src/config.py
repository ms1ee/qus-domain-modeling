"""Configuration management for the maze project.

Holds default settings, algorithm name normalization, difficulty thresholds and
JSON configuration file helpers.
"""

import json
import os

DEFAULT_CONFIG = {
    "default_maze_size": 21,
    "default_start_point": [0, 0],
    "default_iterations": 5,
    "data_directory": "data",
}

DEFAULT_START_POINT = (0, 0)
DEFAULT_MAZE_SIZE = 21
DEFAULT_ITERATIONS = 5

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

_GENERATOR_ALIASES = {
    "dfs": "dfs",
    "prim": "prim",
}

_SOLVER_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
}

# (upper bound of complexity score, level name); scores at or above the last bound are "expert".
DIFFICULTY_THRESHOLDS = ((30.0, "easy"), (50.0, "medium"), (70.0, "hard"))
EXPERT_LEVEL = "expert"


def _normalize_name(name, aliases):
    """Return the canonical algorithm key for a user supplied name, or None."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace(" ", "").replace("-", "_")
    return aliases.get(key)


def normalize_solver_name(name):
    """Map a user supplied solver name (e.g. 'A*', 'BFS') to 'dfs', 'bfs' or 'astar'."""
    return _normalize_name(name, _SOLVER_ALIASES)


def normalize_generator_name(name):
    """Map a user supplied generator name to 'dfs' or 'prim'."""
    return _normalize_name(name, _GENERATOR_ALIASES)


def difficulty_level(score):
    """Translate a numeric complexity score into a difficulty label."""
    for upper_bound, label in DIFFICULTY_THRESHOLDS:
        if score < upper_bound:
            return label
    return EXPERT_LEVEL


def load_config(path=None):
    """Load a JSON configuration file merged over the defaults.

    Returns the default configuration when path is None. Raises FileNotFoundError
    when the file does not exist and ValueError when the JSON is malformed.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file is not valid JSON: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(loaded)
    return config


def save_config(config, path):
    """Save a configuration dictionary as JSON. Returns the path written."""
    if not isinstance(config, dict):
        raise ValueError("config must be a dictionary")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2)
    return path
