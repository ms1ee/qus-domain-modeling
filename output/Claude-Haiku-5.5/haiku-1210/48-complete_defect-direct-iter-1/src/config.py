"""Configuration management for the maze problem project.

Provides default settings and an optional JSON configuration loader.
"""

import copy
import json

DEFAULT_START_POINT = [0, 0]
WALL_VALUE = 1
PATH_VALUE = 0

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
DEFAULT_SAVE_DIR = "data/mazes"
DISCONNECTED_MAZE_PATH = "evaluation/inputs/disconnected_maze.npy"
RANDOM_SEED = None

DEFAULT_CONFIG = {
    "default_start_point": DEFAULT_START_POINT,
    "wall_value": WALL_VALUE,
    "path_value": PATH_VALUE,
    "generators": list(GENERATOR_ALGORITHMS),
    "solvers": list(SOLVER_ALGORITHMS),
    "default_iterations": DEFAULT_ITERATIONS,
    "default_save_dir": DEFAULT_SAVE_DIR,
    "disconnected_maze_path": DISCONNECTED_MAZE_PATH,
    "random_seed": RANDOM_SEED,
}


def load_config(path=None):
    """Load configuration values from a JSON file, merged over the defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        dict: The effective configuration. If the file cannot be read or parsed,
        the defaults are returned and the key ``_load_error`` describes the problem.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        config["_load_error"] = f"could not load configuration from {path!r}: {exc}"
        return config
    if not isinstance(data, dict):
        config["_load_error"] = "configuration file must contain a JSON object"
        return config
    config.update(data)
    return config
