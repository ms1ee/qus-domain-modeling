"""Configuration constants and optional JSON configuration loading."""
import json
import os

DEFAULT_START_POINT = [0, 0]
MIN_MAZE_SIZE = 3
GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3
MAZE_FILE_EXTENSION = ".npy"
CONFIG_FILE_EXTENSION = ".json"

# (upper bound exclusive, label). Scores at or above the last bound are "Expert".
DIFFICULTY_THRESHOLDS = (
    (40.0, "Easy"),
    (100.0, "Medium"),
    (200.0, "Hard"),
)
DIFFICULTY_TOP_LABEL = "Expert"

BRANCH_WEIGHT = 0.5
DEAD_END_WEIGHT = 0.25

DEFAULT_CONFIG = {
    "default_start_point": list(DEFAULT_START_POINT),
    "default_iterations": DEFAULT_ITERATIONS,
    "min_maze_size": MIN_MAZE_SIZE,
    "maze_file_extension": MAZE_FILE_EXTENSION,
}


def get_default_config():
    """Return a fresh copy of the default configuration dictionary."""
    config = dict(DEFAULT_CONFIG)
    config["default_start_point"] = list(DEFAULT_CONFIG["default_start_point"])
    return config


def load_config(path=None):
    """Load configuration from a JSON file, merged over the defaults.

    Raises ValueError with a descriptive message if the file cannot be read or parsed.
    """
    config = get_default_config()
    if path is None:
        return config
    path_str = str(path)
    if not os.path.isfile(path_str):
        raise ValueError(f"configuration file not found: {path_str}")
    try:
        with open(path_str, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"failed to read configuration file: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config.update(data)
    return config
