"""Configuration constants and optional JSON configuration loading.

Maze encoding used throughout the project:
    0 -> passable path cell
    1 -> wall
Coordinates are always [row, column].
"""

import json
import os

PATH_VALUE = 0
WALL_VALUE = 1
VALID_CELL_VALUES = (PATH_VALUE, WALL_VALUE)

MIN_MAZE_SIZE = 1
MAX_MAZE_SIZE = 2000
DEFAULT_START_POINT = (0, 0)

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
DEFAULT_WALL_COUNT = 10
DEFAULT_OUTPUT_DIR = "output"
MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"

DEFAULT_SETTINGS = {
    "default_start_point": [0, 0],
    "default_iterations": DEFAULT_ITERATIONS,
    "default_wall_count": DEFAULT_WALL_COUNT,
    "max_maze_size": MAX_MAZE_SIZE,
    "output_dir": DEFAULT_OUTPUT_DIR,
}


def load_config(path=None):
    """Return configuration settings merged over the defaults.

    If ``path`` is None, missing, or unreadable/invalid JSON, the defaults are returned.
    """
    settings = dict(DEFAULT_SETTINGS)
    if path is None or not os.path.isfile(str(path)):
        return settings
    try:
        with open(str(path), "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return settings
    if isinstance(data, dict):
        for key, value in data.items():
            if key in settings:
                settings[key] = value
    return settings
