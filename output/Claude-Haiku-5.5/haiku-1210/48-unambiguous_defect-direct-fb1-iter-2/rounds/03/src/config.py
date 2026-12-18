"""Configuration defaults for the maze project.

Settings can be overridden by a JSON file passed to load_config().
"""

import json
import os

DEFAULT_START_POINT = (0, 0)
MIN_MAZE_SIZE = 3
DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3
COMPLEXITY_WEIGHTS = {"path_length": 0.4, "branch_points": 0.3, "dead_ends": 0.3}
# (upper score bound, label); scores above the last bound are labelled EXPERT_LABEL
DIFFICULTY_THRESHOLDS = ((15.0, "easy"), (40.0, "medium"), (80.0, "hard"))
EXPERT_LABEL = "expert"
MAZE_SUFFIX = ".npy"
METADATA_SUFFIX = ".json"

_OVERRIDABLE = {
    "MIN_MAZE_SIZE",
    "DEFAULT_ITERATIONS",
    "COMPLEXITY_WEIGHTS",
    "MAZE_SUFFIX",
    "METADATA_SUFFIX",
}


def load_config(path=None):
    """Return a dict of configuration settings.

    If `path` is given, the JSON file at that path may override a subset of
    settings (MIN_MAZE_SIZE, DEFAULT_ITERATIONS, COMPLEXITY_WEIGHTS,
    MAZE_SUFFIX, METADATA_SUFFIX). Raises ValueError with a clear message on
    a missing, unreadable or malformed file.
    """
    settings = {
        "DEFAULT_START_POINT": DEFAULT_START_POINT,
        "MIN_MAZE_SIZE": MIN_MAZE_SIZE,
        "DEFAULT_ALGORITHMS": DEFAULT_ALGORITHMS,
        "DEFAULT_ITERATIONS": DEFAULT_ITERATIONS,
        "COMPLEXITY_WEIGHTS": dict(COMPLEXITY_WEIGHTS),
        "DIFFICULTY_THRESHOLDS": DIFFICULTY_THRESHOLDS,
        "MAZE_SUFFIX": MAZE_SUFFIX,
        "METADATA_SUFFIX": METADATA_SUFFIX,
    }
    if path is None:
        return settings
    if not os.path.isfile(path):
        raise ValueError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            overrides = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(overrides, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in overrides.items():
        if key in _OVERRIDABLE:
            settings[key] = value
    return settings
