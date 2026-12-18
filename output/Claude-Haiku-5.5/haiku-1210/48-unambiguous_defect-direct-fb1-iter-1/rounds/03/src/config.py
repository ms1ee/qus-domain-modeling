"""Configuration management for the maze generation and solving project."""

import json
import os

MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1001
DEFAULT_START_POINT = (0, 0)
DEFAULT_WALL_COUNT = 10
DEFAULT_ITERATIONS = 3
DEFAULT_SEED = None
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"
DEFAULT_OUTPUT_DIR = os.path.join("evaluation", "outputs")

# Weights used by the maze complexity score.
COMPLEXITY_WEIGHTS = {
    "size": 10.0,      # multiplied by log2(open_cells + 1)
    "branch": 0.5,     # per branch point
    "dead_end": 0.5,   # per dead end
    "path": 0.3,       # per step of the longest shortest-path
}

# (upper bound of score exclusive, label). Scores at or above the last bound are "expert".
DIFFICULTY_THRESHOLDS = ((30.0, "easy"), (60.0, "medium"), (90.0, "hard"))
DIFFICULTY_TOP_LABEL = "expert"


def get_default_config():
    """Return the default configuration as a dictionary."""
    return {
        "min_maze_size": MIN_MAZE_SIZE,
        "max_maze_size": MAX_MAZE_SIZE,
        "default_start_point": list(DEFAULT_START_POINT),
        "default_wall_count": DEFAULT_WALL_COUNT,
        "default_iterations": DEFAULT_ITERATIONS,
        "default_seed": DEFAULT_SEED,
        "supported_generators": list(SUPPORTED_GENERATORS),
        "supported_solvers": list(SUPPORTED_SOLVERS),
        "maze_file_extension": MAZE_FILE_EXTENSION,
        "metadata_file_extension": METADATA_FILE_EXTENSION,
        "default_output_dir": DEFAULT_OUTPUT_DIR,
        "complexity_weights": dict(COMPLEXITY_WEIGHTS),
    }


def load_config(path=None):
    """Load configuration overrides from a JSON file.

    Unknown keys are ignored. Raises ValueError if the file cannot be parsed
    and OSError if it cannot be read.
    """
    settings = get_default_config()
    if path is None:
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            overrides = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in configuration file {path}: {exc}") from exc
    if not isinstance(overrides, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in overrides.items():
        if key in settings:
            settings[key] = value
    return settings
