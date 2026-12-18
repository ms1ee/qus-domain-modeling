"""Configuration constants for the maze problem system.

Values here are defaults. Other modules import them rather than hard-coding
the same numbers, so changing a value here changes the behaviour everywhere.
"""

from __future__ import annotations

DEFAULT_START_POINT = (0, 0)
DEFAULT_MAZE_SIZE = 21
DEFAULT_RANDOM_SEED = None

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3

# Data management
MAZE_FILE_EXTENSION = ".npy"
METADATA_SUFFIX = ".meta.json"
METADATA_FORMAT_TAG = "maze-npy-v1"
DEFAULT_DATA_DIR = "data/mazes"

# Complexity evaluation
# Each raw ratio is multiplied by this saturation factor and capped at 1.0,
# so that typical mazes map onto the full 0-100 score range.
COMPLEXITY_SATURATION = 4.0
COMPLEXITY_WEIGHTS = {
    "path": 0.5,
    "branch": 0.25,
    "dead_end": 0.25,
}

# (upper bound of score, label). The first matching bound is used.
DIFFICULTY_THRESHOLDS = (
    (25.0, "Easy"),
    (50.0, "Medium"),
    (75.0, "Hard"),
    (float("inf"), "Expert"),
)
