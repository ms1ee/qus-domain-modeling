"""Configuration management for the maze project."""

import copy
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
EVALUATION_INPUT_DIR = PROJECT_ROOT / "evaluation" / "inputs"
DISCONNECTED_MAZE_PATH = EVALUATION_INPUT_DIR / "disconnected_maze.npy"

DEFAULT_CONFIG = {
    "default_maze_size": 21,
    "default_start_point": [0, 0],
    "default_iterations": 3,
    "generator_algorithms": ["dfs", "prim"],
    "solver_algorithms": ["dfs", "bfs", "astar"],
    "data_dir": str(DATA_DIR),
    "difficulty_thresholds": {"easy": 25, "medium": 50, "hard": 75},
}


def load_config(config_path=None):
    """Load configuration from a JSON file merged over the defaults.

    Never raises: on read or parse problems the defaults are returned with
    a "load_error" entry describing the problem.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    if config_path is None:
        return config
    path = Path(config_path)
    try:
        with path.open("r", encoding="utf-8") as handle:
            user_config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        config["load_error"] = f"could not load config file '{path}': {exc}"
        return config
    if not isinstance(user_config, dict):
        config["load_error"] = f"config file '{path}' must contain a JSON object"
        return config
    config.update(user_config)
    return config


def save_config(config, config_path):
    """Save configuration as JSON. Returns (success, error_message_or_None)."""
    path = Path(config_path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2)
    except (OSError, TypeError, ValueError) as exc:
        return False, f"could not save config file '{path}': {exc}"
    return True, None
