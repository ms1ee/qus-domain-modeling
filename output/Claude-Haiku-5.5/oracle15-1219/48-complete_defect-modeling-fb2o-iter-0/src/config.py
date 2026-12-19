"""Configuration management for the maze project.

Holds the shared constants (cell encoding, default sizes, scoring weights)
and a loader that merges an optional JSON configuration file over the
built-in defaults.
"""
import json
import os

# Cell encoding used across the whole project.
WALL = 1
PASSAGE = 0

# Defaults
DEFAULT_START_POINT = [0, 0]
DEFAULT_MAZE_SIZE = (21, 21)
DEFAULT_ITERATIONS = 3
ASTAR_HEURISTIC = "manhattan"

# Paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_CONFIG_PATH = os.path.join(PROJECT_ROOT, "config.json")
METADATA_SUFFIX = ".meta.json"

# 4-connected movement: up, down, left, right
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

# Complexity evaluation
COMPLEXITY_WEIGHTS = {"path": 0.4, "branch": 0.3, "dead_end": 0.3}
COMPLEXITY_RATIO_SCALES = {"path": 2.0, "branch": 4.0, "dead_end": 5.0}
# (upper bound of score, label); score < upper bound -> label
DIFFICULTY_LEVELS = (
    (25.0, "easy"),
    (50.0, "medium"),
    (75.0, "hard"),
    (float("inf"), "expert"),
)


def load_config(path=None):
    """Return the effective configuration dictionary.

    Built-in defaults are overlaid with the JSON object found at ``path``
    (or ``config.json`` in the project root). Missing or malformed files
    silently fall back to the defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        dict: The merged configuration.
    """
    config = {
        "default_size": list(DEFAULT_MAZE_SIZE),
        "default_iterations": DEFAULT_ITERATIONS,
        "data_dir": DEFAULT_DATA_DIR,
        "astar_heuristic": ASTAR_HEURISTIC,
    }
    config_path = path or DEFAULT_CONFIG_PATH
    if os.path.isfile(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                user_config = json.load(handle)
            if isinstance(user_config, dict):
                config.update(user_config)
        except (OSError, json.JSONDecodeError):
            pass
    return config
