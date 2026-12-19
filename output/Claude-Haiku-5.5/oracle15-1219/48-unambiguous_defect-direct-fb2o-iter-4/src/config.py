"""Configuration management for the maze project.

Holds project-wide constants and loads optional JSON configuration files.
"""

import copy
import json

PATH = 0
WALL = 1
MIN_MAZE_SIZE = 3
DEFAULT_MAZE_SIZE = 21
DEFAULT_START_POINT = (0, 0)
GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_CONFIG = {
    "default_maze_size": DEFAULT_MAZE_SIZE,
    "default_start_point": [0, 0],
    "default_wall_count": 10,
    "default_iterations": 3,
    "random_seed": None,
    "metadata_suffix": ".json",
}


def load_config(config_path=None):
    """Return a configuration dictionary.

    Args:
        config_path: Optional path to a JSON file whose keys override the defaults.

    Returns:
        dict: The merged configuration.

    Raises:
        ValueError: If the configuration file cannot be read or is malformed.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if config_path is None:
        return config
    try:
        with open(str(config_path), "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise ValueError(f"cannot read configuration file '{config_path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file '{config_path}' is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        config[key] = value
    return config
