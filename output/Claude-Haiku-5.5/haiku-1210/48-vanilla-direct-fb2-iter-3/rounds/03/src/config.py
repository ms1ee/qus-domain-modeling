"""Configuration management for the maze project."""

import copy
import json
import os

# Coordinates use [row, column] format everywhere.
DEFAULT_START_POINT = [0, 0]

# Four-neighbourhood moves: up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Accepted spellings for solver names (case-insensitive) -> canonical name.
ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
    "a star": "astar",
}

# Weights used by the complexity score.
COMPLEXITY_WEIGHTS = {
    "path_length": 0.4,
    "branch_points": 0.3,
    "dead_ends": 0.3,
}

# (upper bound of score, label); scores above the last bound are "Expert".
DIFFICULTY_THRESHOLDS = (
    (20.0, "Easy"),
    (60.0, "Medium"),
    (120.0, "Hard"),
)
EXPERT_LABEL = "Expert"

DEFAULT_ITERATIONS = 3
DEFAULT_COMPARISON_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_CONFIG = {
    "default_start_point": list(DEFAULT_START_POINT),
    "default_iterations": DEFAULT_ITERATIONS,
    "comparison_algorithms": list(DEFAULT_COMPARISON_ALGORITHMS),
    "complexity_weights": dict(COMPLEXITY_WEIGHTS),
    "maze_file_extension": ".npy",
}


def normalize_algorithm_name(name):
    """Return the canonical solver name ("dfs", "bfs", "astar") or None if unknown."""
    if not isinstance(name, str):
        return None
    return ALGORITHM_ALIASES.get(name.strip().lower())


def get_difficulty_level(score):
    """Map a numeric complexity score to a difficulty label."""
    for upper_bound, label in DIFFICULTY_THRESHOLDS:
        if score <= upper_bound:
            return label
    return EXPERT_LABEL


def load_config(path=None):
    """Load a JSON configuration file merged over the defaults.

    Missing or malformed files fall back to the defaults; the problem is
    reported in the ``config_error`` key instead of raising.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"configuration file not found: {path}")
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if not isinstance(loaded, dict):
            raise ValueError("configuration file must contain a JSON object")
        config.update(loaded)
    except (OSError, ValueError) as exc:
        config["config_error"] = str(exc)
    return config
