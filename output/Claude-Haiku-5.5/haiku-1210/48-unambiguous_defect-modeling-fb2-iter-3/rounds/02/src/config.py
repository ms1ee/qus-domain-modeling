"""Configuration defaults and loading helpers for the maze project."""

import json
import os

PATH_VALUE = 0
WALL_VALUE = 1

DEFAULT_START_POINT = (0, 0)
DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000
DEFAULT_DATA_DIR = "."
DEFAULT_HEURISTIC = "manhattan"

# (upper bound of complexity score, label). Scores at or above the last bound are "expert".
DIFFICULTY_THRESHOLDS = ((15.0, "easy"), (30.0, "medium"), (50.0, "hard"))
EXPERT_LABEL = "expert"

DEFAULTS = {
    "default_start_point": list(DEFAULT_START_POINT),
    "default_algorithms": list(DEFAULT_ALGORITHMS),
    "default_iterations": DEFAULT_ITERATIONS,
    "default_data_dir": DEFAULT_DATA_DIR,
    "default_heuristic": DEFAULT_HEURISTIC,
}


def load_config(path=None):
    """Return configuration values, optionally overridden by a JSON file.

    Args:
        path: Optional path to a JSON object file with configuration overrides.

    Returns:
        dict: Merged configuration dictionary.

    Raises:
        ValueError: If the file exists but cannot be parsed or is not a JSON object.
    """
    config = dict(DEFAULTS)
    if path is None:
        return config
    if not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
