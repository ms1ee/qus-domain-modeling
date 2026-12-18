"""Configuration defaults for the maze problem project."""

from typing import Dict, List, Tuple

# Default starting points per generation algorithm ([row, column]).
DEFAULT_START_POINTS: Dict[str, List[int]] = {
    "dfs": [0, 0],
    "prim": [1, 1],
}

# Path finding / analysis defaults.
DEFAULT_ALGORITHMS: List[str] = ["dfs", "bfs", "astar"]
DEFAULT_ITERATIONS: int = 5

# Data management defaults.
DEFAULT_SAVE_DIR: str = "outputs"
DISCONNECTED_TEST_MAZE: str = "evaluation/inputs/disconnected_maze.npy"

# Complexity evaluation.
# Mazes larger than this (in their longest side) get a size penalty so that
# a small maze with the same structure scores higher than a large one.
COMPLEXITY_NORMALIZATION_SIZE: int = 20
DIFFICULTY_THRESHOLDS: Tuple[Tuple[float, str], ...] = (
    (20.0, "easy"),
    (40.0, "medium"),
    (60.0, "hard"),
)
DIFFICULTY_TOP_LEVEL: str = "expert"
