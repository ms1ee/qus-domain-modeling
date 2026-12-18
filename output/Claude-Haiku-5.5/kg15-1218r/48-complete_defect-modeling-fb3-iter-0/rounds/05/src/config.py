"""Configuration constants for the maze problem project."""

import os

# Maze cell values
WALL_VALUE = 1
OPEN_VALUE = 0

# Default starting coordinate in [row, column] format
DEFAULT_START_POINT = [0, 0]

# Algorithm identifiers
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Accepted spellings of algorithm names mapped to canonical identifiers
ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
    "prim": "prim",
}


def normalize_algorithm_name(name):
    """Return the canonical algorithm identifier, or None if unsupported."""
    if not isinstance(name, str):
        return None
    return ALGORITHM_ALIASES.get(name.strip().lower().replace(" ", ""))


# 4-connected movement directions as (row_delta, column_delta)
NEIGHBOR_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

# Distance between adjacent maze cells during generation. Cells sit at even
# coordinates; odd coordinates hold passages/walls between cells.
CELL_STEP = 2

# Performance analysis defaults
DEFAULT_ITERATIONS = 3
ASTAR_RECOMMENDATION_RATIO = 0.8

# Complexity difficulty thresholds: (upper bound of score, label).
# Scores at or above the last threshold are labelled "Expert".
DIFFICULTY_THRESHOLDS = ((30.0, "Easy"), (55.0, "Medium"), (80.0, "Hard"))
DIFFICULTY_TOP_LABEL = "Expert"

# Data management defaults
DEFAULT_DATA_DIR = os.path.join("data", "mazes")
MAZE_FILE_EXTENSION = ".npy"
METADATA_SUFFIX = ".meta.json"
UNKNOWN_ALGORITHM = "unknown"
