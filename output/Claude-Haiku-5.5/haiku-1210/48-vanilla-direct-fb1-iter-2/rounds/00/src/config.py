"""Configuration management for the maze project.

Holds project-wide constants and provides JSON-based configuration loading
and saving. Missing configuration files fall back to the built-in defaults.
"""

import copy
import json
import os

DEFAULT_START_POINT = (0, 0)
GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_COMPARE_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 5
MAX_MAZE_DIMENSION = 2001
DIFFICULTY_THRESHOLDS = ((50, "easy"), (150, "medium"), (300, "hard"))
DIFFICULTY_TOP_LABEL = "expert"
MAZE_FILE_EXTENSION = ".npy"
DEFAULT_SAVE_DIR = "output/mazes"

DEFAULT_CONFIG = {
    "default_start_point": [0, 0],
    "generator_algorithms": list(GENERATOR_ALGORITHMS),
    "solver_algorithms": list(SOLVER_ALGORITHMS),
    "compare_algorithms": list(DEFAULT_COMPARE_ALGORITHMS),
    "default_iterations": DEFAULT_ITERATIONS,
    "max_maze_dimension": MAX_MAZE_DIMENSION,
    "difficulty_thresholds": [[limit, label] for limit, label in DIFFICULTY_THRESHOLDS],
    "default_save_dir": DEFAULT_SAVE_DIR,
    "file_extension": MAZE_FILE_EXTENSION,
}


def load_config(path=None):
    """Load configuration from a JSON file, merged over the defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        dict: The effective configuration. Unknown keys are ignored.

    Raises:
        ValueError: If the file exists but does not contain a valid JSON object.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None or not os.path.isfile(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"configuration file is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key in config:
        if key in data:
            config[key] = data[key]
    return config


def save_config(config, path):
    """Save a configuration dictionary as JSON.

    Args:
        config: Dictionary of configuration values (must be JSON serialisable).
        path: Destination file path.

    Raises:
        ValueError: If config is not a dict or cannot be serialised.
    """
    if not isinstance(config, dict):
        raise ValueError("configuration must be a dictionary")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"configuration cannot be serialised: {exc}") from exc
