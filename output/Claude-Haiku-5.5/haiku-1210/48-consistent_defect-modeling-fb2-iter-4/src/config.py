"""Configuration management for the maze project."""

import copy
import json
import os

DEFAULT_CONFIG = {
    "default_dfs_start": [0, 0],
    "default_prim_start": [1, 1],
    "default_maze_size": [21, 21],
    "default_iterations": 3,
    "supported_generators": ["dfs", "prim"],
    "supported_solvers": ["dfs", "bfs", "astar"],
    "path_value": 0,
    "wall_value": 1,
    "complexity_thresholds": {"hard": 15.0, "medium": 8.0},
    "evaluation_input_dir": "evaluation/inputs",
}


def load_config(config_path=None):
    """Return the configuration dictionary.

    Values from a JSON file override defaults only for known keys. A missing
    or unreadable file silently falls back to the defaults.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if config_path is None or not os.path.isfile(config_path):
        return config
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return config
    if isinstance(user_config, dict):
        for key, value in user_config.items():
            if key in DEFAULT_CONFIG:
                config[key] = value
    return config
