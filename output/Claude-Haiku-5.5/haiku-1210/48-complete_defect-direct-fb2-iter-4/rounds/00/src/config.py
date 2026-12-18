"""Configuration constants and JSON configuration loading for the maze system."""

import json
import os

WALL = 1
PASSAGE = 0

DEFAULT_START_POINT = [0, 0]

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_COMPARE_ALGORITHMS = ("dfs", "bfs", "astar")

MIN_MAZE_DIMENSION = 1
MAX_ITERATIONS = 10000

NPY_EXTENSION = ".npy"
METADATA_SUFFIX = ".meta.json"
FORMAT_VERSION = 1

# (upper bound of score, label); scores are in the range [0, 100]
DIFFICULTY_LEVELS = (
    (25.0, "Easy"),
    (50.0, "Medium"),
    (75.0, "Hard"),
    (float("inf"), "Expert"),
)

DEFAULT_CONFIG = {
    "default_iterations": 5,
    "default_wall_count": 0,
    "data_dir": "data",
}


def load_config(path=None):
    """Return the configuration dictionary.

    Values from the JSON file at ``path`` override the defaults. When ``path``
    is None the defaults are returned.

    Raises:
        FileNotFoundError: if ``path`` is given but does not exist.
        ValueError: if the file does not contain a valid JSON object.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError(f"configuration file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in configuration file: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
