"""Configuration management for the maze project.

Holds the global constants shared by all modules and a helper that loads
optional overrides from a JSON configuration file.
"""

import json
import os

# Cell encoding used by every maze matrix in the system.
PASSABLE = 0
WALL = 1

# Default starting point of generated mazes, as [row, column].
DEFAULT_START_POINT = [0, 0]

# Size limits for generated mazes (per dimension).
MIN_MAZE_DIMENSION = 3
MAX_MAZE_DIMENSION = 1000

# Algorithm identifiers.
GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_COMPARISON_ALGORITHMS = ("dfs", "bfs", "astar")

# Performance analysis settings.
DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000

# Complexity score thresholds: (upper bound exclusive, label).
DIFFICULTY_THRESHOLDS = ((25.0, "easy"), (50.0, "medium"), (75.0, "hard"))
EXPERT_LABEL = "expert"

# Data management settings.
DATA_FORMAT_VERSION = 1
DEFAULT_SAVE_DIR = "data/mazes"

DEFAULT_CONFIG = {
    "min_maze_dimension": MIN_MAZE_DIMENSION,
    "max_maze_dimension": MAX_MAZE_DIMENSION,
    "default_iterations": DEFAULT_ITERATIONS,
    "max_iterations": MAX_ITERATIONS,
    "default_save_dir": DEFAULT_SAVE_DIR,
    "random_seed": None,
}


def load_config(path=None):
    """Return the configuration dictionary.

    Defaults are always present. If ``path`` points to a readable JSON file
    containing a JSON object, its known keys override the defaults. Missing or
    unreadable files silently fall back to the defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        dict: Configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, ValueError):
        return config
    if isinstance(loaded, dict):
        for key in DEFAULT_CONFIG:
            if key in loaded:
                config[key] = loaded[key]
    return config
