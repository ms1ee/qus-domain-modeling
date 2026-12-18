"""Configuration management for the maze problem project.

Holds default settings, the list of supported algorithm names, and helpers for
loading optional JSON configuration files and normalizing algorithm names.
"""

import json
import os

MIN_MAZE_SIZE = 3
DEFAULT_START_POINT = [0, 0]

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "prim": "prim",
}

DEFAULT_CONFIG = {
    "default_generator": "dfs",
    "default_solver": "astar",
    "default_maze_size": 21,
    "min_maze_size": MIN_MAZE_SIZE,
    "default_start_point": DEFAULT_START_POINT,
    "comparison_iterations": 5,
    "output_directory": "outputs",
}


def normalize_algorithm_name(name, allowed):
    """Return the canonical algorithm name or raise an error.

    Args:
        name: Algorithm name supplied by the caller (case-insensitive, aliases allowed).
        allowed: Iterable of canonical names that are acceptable in this context.

    Returns:
        str: canonical algorithm name, e.g. "astar".

    Raises:
        TypeError: If name is not a string.
        ValueError: If the algorithm is unknown or not allowed.
    """
    if not isinstance(name, str):
        raise TypeError(f"algorithm name must be a string, got {type(name).__name__}")
    key = name.strip().lower()
    canonical = ALGORITHM_ALIASES.get(key)
    if canonical is None or canonical not in allowed:
        raise ValueError(
            f"unsupported algorithm '{name}'; expected one of {list(allowed)}"
        )
    return canonical


def load_config(path=None):
    """Load configuration defaults optionally overridden by a JSON file.

    Args:
        path: Optional path to a JSON file containing a dictionary of overrides.

    Returns:
        dict: merged configuration.

    Raises:
        FileNotFoundError: If the given path does not exist.
        ValueError: If the file is not a valid JSON object.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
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
