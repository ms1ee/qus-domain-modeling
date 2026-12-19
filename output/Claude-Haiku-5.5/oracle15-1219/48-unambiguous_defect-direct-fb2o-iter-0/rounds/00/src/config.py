"""Central configuration constants and optional JSON configuration loading."""

import json

WALL = 1
PATH = 0

# Orthogonal moves as (row_delta, col_delta)
MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1))

MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001
DEFAULT_START_POINT = [0, 0]
DEFAULT_ITERATIONS = 3

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")
ALGORITHM_ALIASES = {"a*": "astar", "a_star": "astar"}

COMPLEXITY_WEIGHTS = {"path_length": 0.4, "branch_points": 0.3, "dead_ends": 0.3}
# (upper bound of complexity score, difficulty label)
DIFFICULTY_LEVELS = ((25.0, "easy"), (60.0, "medium"), (120.0, "hard"))
DEFAULT_DIFFICULTY = "very hard"

METADATA_SUFFIX = ".meta.json"
DEFAULT_SAVE_DIR = "data/mazes"

DEFAULT_CONFIG = {
    "min_maze_size": MIN_MAZE_SIZE,
    "max_maze_size": MAX_MAZE_SIZE,
    "default_iterations": DEFAULT_ITERATIONS,
    "default_save_dir": DEFAULT_SAVE_DIR,
    "random_seed": None,
}


def load_config(path=None):
    """Return configuration dictionary, optionally merged with a JSON file.

    On read or parse failure the defaults are returned and the key
    'load_error' describes the problem.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        config["load_error"] = f"could not load config '{path}': {exc}"
        return config
    if isinstance(loaded, dict):
        for key, value in loaded.items():
            if key in DEFAULT_CONFIG:
                config[key] = value
    else:
        config["load_error"] = "configuration file must contain a JSON object"
    return config
