"""Configuration management for the maze project.

Default settings live in DEFAULT_CONFIG. Optional JSON overrides can be merged
in with load_config().
"""

import copy
import json
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DISCONNECTED_MAZE_PATH = os.path.join("evaluation", "inputs", "disconnected_maze.npy")

WALL_VALUE = 1
PATH_VALUE = 0

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "min_maze_size": 3,
    "default_generation_algorithm": "dfs",
    "default_iterations": 3,
    "data_dir": DATA_DIR,
    "disconnected_maze_path": DISCONNECTED_MAZE_PATH,
    "wall_value": WALL_VALUE,
    "path_value": PATH_VALUE,
}


def load_config(config_path=None):
    """Return the configuration dictionary.

    Args:
        config_path: optional path to a JSON file containing a JSON object whose
            keys override DEFAULT_CONFIG.

    Returns:
        dict with all configuration values.

    Raises:
        ValueError: if the file is missing, not valid JSON, or not a JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if config_path is None:
        return config
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            overrides = json.load(handle)
    except FileNotFoundError:
        raise ValueError(f"config file not found: {config_path}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in config file {config_path}: {exc}")
    if not isinstance(overrides, dict):
        raise ValueError("config file must contain a JSON object")
    config.update(overrides)
    return config
