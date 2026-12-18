"""Configuration constants and helper functions for the maze project."""

import json
import os

WALL = 1
PASSAGE = 0

MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001

DEFAULT_START_POINT = (0, 0)
DEFAULT_ITERATIONS = 3
DEFAULT_MAZE_EXTENSION = ".npy"
METADATA_SUFFIX = ".meta.json"

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "prim": "prim",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}

# (upper bound of score for this level, label). Scores are in the range 0..100.
DIFFICULTY_LEVELS = (
    (25.0, "easy"),
    (50.0, "medium"),
    (75.0, "hard"),
    (float("inf"), "expert"),
)

DEFAULT_CONFIG = {
    "maze_size": 21,
    "generator": "dfs",
    "solver": "astar",
    "iterations": DEFAULT_ITERATIONS,
    "seed": None,
}


def normalize_algorithm_name(name, allowed):
    """Return the canonical algorithm name or raise ValueError.

    Args:
        name: user supplied algorithm name (case-insensitive, aliases allowed).
        allowed: iterable of canonical names that are accepted in this context.
    """
    if not isinstance(name, str):
        raise ValueError(
            f"algorithm name must be a string, got {type(name).__name__}"
        )
    canonical = ALGORITHM_ALIASES.get(name.strip().lower())
    if canonical is None or canonical not in allowed:
        raise ValueError(
            f"unsupported algorithm '{name}'; expected one of: {', '.join(allowed)}"
        )
    return canonical


def load_config(path=None):
    """Load project configuration from a JSON file merged over the defaults.

    Args:
        path: optional path to a JSON file. When None, defaults are returned.

    Raises:
        FileNotFoundError: if the given file does not exist.
        ValueError: if the file is not a valid JSON object.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in configuration file: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
