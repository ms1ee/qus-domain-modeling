"""Configuration constants and JSON configuration helpers for the maze project."""

import copy
import json

WALL_VALUE = 1
OPEN_VALUE = 0

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")

MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"

DEFAULT_ITERATIONS = 5

DEFAULT_CONFIG = {
    "generation": {
        "default_algorithm": "dfs",
        "default_start_point": [0, 0],
    },
    "performance": {
        "default_iterations": DEFAULT_ITERATIONS,
        "algorithms": list(SOLVING_ALGORITHMS),
    },
    "data": {
        "maze_extension": MAZE_FILE_EXTENSION,
        "metadata_extension": METADATA_FILE_EXTENSION,
    },
}


def load_config(path=None):
    """Return the configuration dictionary.

    When ``path`` is None the built-in defaults are returned. Otherwise the
    JSON file at ``path`` is merged over the defaults.

    Raises:
        ValueError: if the file cannot be read or does not contain a JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path!r}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        if isinstance(value, dict) and isinstance(config.get(key), dict):
            config[key].update(value)
        else:
            config[key] = value
    return config


def save_config(config, path):
    """Write ``config`` to ``path`` as JSON. Returns True on success, False otherwise."""
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2)
        return True
    except (OSError, TypeError, ValueError):
        return False
