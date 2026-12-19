"""Configuration constants and configuration file management."""

import json
import os

WALL = 1
PATH = 0

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_START_POINT = [0, 0]
DEFAULT_ITERATIONS = 3

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
ALGORITHM_ALIASES = {"a*": "astar", "a_star": "astar"}

DATA_FILE_EXTENSION = ".npy"
METADATA_EXTENSION = ".json"

# Complexity score thresholds: (upper bound exclusive, label)
DIFFICULTY_THRESHOLDS = ((30.0, "easy"), (55.0, "medium"), (75.0, "hard"))
DIFFICULTY_TOP_LABEL = "expert"

DEFAULT_CONFIG = {
    "default_generator": "dfs",
    "default_solver": "astar",
    "default_iterations": DEFAULT_ITERATIONS,
    "default_seed": None,
    "default_start_point": [0, 0],
}


def normalize_algorithm_name(name, supported):
    """Return the canonical lower-case algorithm name or None if unsupported."""
    if not isinstance(name, str):
        return None
    key = name.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    return key if key in supported else None


def load_config(path=None):
    """Load configuration from a JSON file, merged over the defaults.

    Args:
        path: optional path to a .json configuration file.

    Returns:
        dict containing all configuration keys.

    Raises:
        ValueError: if the configuration file cannot be read or parsed.
    """
    config = dict(DEFAULT_CONFIG)
    config["default_start_point"] = list(DEFAULT_CONFIG["default_start_point"])
    if path is None:
        return config
    if not os.path.isfile(path):
        raise ValueError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(loaded)
    return config
