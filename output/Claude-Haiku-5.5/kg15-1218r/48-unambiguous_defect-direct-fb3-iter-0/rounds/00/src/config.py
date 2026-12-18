"""Configuration management for the maze project.

Provides default settings and a helper to load overrides from a JSON file.
"""

import copy
import json

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "default_wall_count": 10,
    "default_iterations": 3,
    "max_cells_per_side": 500,
    "difficulty_thresholds": {"easy": 20.0, "medium": 45.0, "hard": 80.0},
    "maze_file_extension": ".npy",
    "metadata_file_extension": ".json",
}


def load_config(path=None):
    """Return a configuration dictionary.

    Parameters:
        path: optional path to a JSON file whose top-level keys override the
              defaults. If None, the defaults are returned.

    Returns:
        dict with the merged configuration.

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
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
