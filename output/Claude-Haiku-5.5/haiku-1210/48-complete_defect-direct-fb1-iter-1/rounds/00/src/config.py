"""Configuration management for the maze project."""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVALUATION_INPUT_DIR = os.path.join(PROJECT_ROOT, "evaluation", "inputs")
DISCONNECTED_MAZE_FILE = "disconnected_maze.npy"

WALL_VALUE = 1
PATH_VALUE = 0

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "default_iterations": 3,
    "difficulty_thresholds": [
        [25.0, "Easy"],
        [50.0, "Medium"],
        [75.0, "Hard"],
        [100.0, "Expert"],
    ],
}


def load_config(path=None):
    """Return the configuration dictionary.

    If ``path`` is given, the JSON object stored there overrides the defaults
    for known keys. Raises ValueError with a descriptive message when the file
    is missing, unreadable, or does not contain a JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise ValueError(f"config file not found: {path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid config file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("config file must contain a JSON object")
    for key, value in data.items():
        if key in config:
            config[key] = value
    return config


def difficulty_level(score, thresholds=None):
    """Map a complexity score (0-100) to a difficulty label."""
    if thresholds is None:
        thresholds = DEFAULT_CONFIG["difficulty_thresholds"]
    for limit, label in thresholds:
        if score <= limit:
            return label
    return thresholds[-1][1]
