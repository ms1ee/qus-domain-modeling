"""Configuration management for the maze project.

All tunable constants live here. ``load_config`` can read overrides from a
JSON file, but the module-level constants are the defaults used by the rest
of the code base.
"""

import json

MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001
DEFAULT_START_POINT = (0, 0)
DEFAULT_ITERATIONS = 3
DEFAULT_WALL_COUNT = 10
RANDOM_SEED = None
DEFAULT_SAVE_DIR = "mazes"
MAZE_FILE_EXTENSION = ".npy"
METADATA_SUFFIX = ".meta.json"

# (row_delta, col_delta) for 4-connected movement.
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Complexity score thresholds: score < limit -> label.
COMPLEXITY_THRESHOLDS = (("Easy", 15.0), ("Medium", 50.0), ("Hard", 120.0))
DIFFICULTY_EXPERT = "Expert"

_CONFIG_KEYS = (
    "MIN_MAZE_SIZE",
    "MAX_MAZE_SIZE",
    "DEFAULT_START_POINT",
    "DEFAULT_ITERATIONS",
    "DEFAULT_WALL_COUNT",
    "RANDOM_SEED",
    "DEFAULT_SAVE_DIR",
    "MAZE_FILE_EXTENSION",
    "METADATA_SUFFIX",
)


def get_config():
    """Return the current configuration as a dictionary."""
    module_globals = globals()
    return {key: module_globals[key] for key in _CONFIG_KEYS}


def load_config(path=None):
    """Load configuration overrides from a JSON file.

    Only keys known to ``get_config`` are accepted; unknown keys are ignored.
    The module constants are not modified; the merged dictionary is returned.

    Raises:
        ValueError: if the file cannot be read or is not a JSON object.
    """
    config = get_config()
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key in _CONFIG_KEYS:
        if key in data:
            config[key] = data[key]
    return config
