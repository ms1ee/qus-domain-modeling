"""Configuration constants and optional JSON configuration loading."""

import json
import os

MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001
DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)
DEFAULT_ITERATIONS = 5
GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")
DIFFICULTY_THRESHOLDS = ((25.0, "Easy"), (35.0, "Medium"), (45.0, "Hard"))
DIFFICULTY_DEFAULT = "Expert"
COMPLEXITY_WEIGHTS = {"path": 0.6, "branch": 0.2, "dead_end": 0.2}
EVALUATION_INPUTS_DIR = os.path.join("evaluation", "inputs")


def load_config(path=None):
    """Return the project configuration as a dictionary.

    Defaults are returned when no path is given. When a JSON file path is
    given, its top-level keys override the defaults.

    Raises:
        FileNotFoundError: if the config file does not exist.
        ValueError: if the config file is not a valid JSON object.
    """
    config = {
        "min_maze_size": MIN_MAZE_SIZE,
        "max_maze_size": MAX_MAZE_SIZE,
        "dfs_default_start": list(DFS_DEFAULT_START),
        "prim_default_start": list(PRIM_DEFAULT_START),
        "default_iterations": DEFAULT_ITERATIONS,
        "generator_algorithms": list(GENERATOR_ALGORITHMS),
        "solver_algorithms": list(SOLVER_ALGORITHMS),
        "difficulty_thresholds": [list(item) for item in DIFFICULTY_THRESHOLDS],
        "difficulty_default": DIFFICULTY_DEFAULT,
        "complexity_weights": dict(COMPLEXITY_WEIGHTS),
        "evaluation_inputs_dir": EVALUATION_INPUTS_DIR,
    }
    if path is None:
        return config
    if not os.path.isfile(path):
        raise FileNotFoundError(f"config file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except ValueError as exc:
        raise ValueError(f"invalid JSON in config file {path}: {exc}") from exc
    if not isinstance(user_config, dict):
        raise ValueError("config file must contain a JSON object")
    config.update(user_config)
    return config
