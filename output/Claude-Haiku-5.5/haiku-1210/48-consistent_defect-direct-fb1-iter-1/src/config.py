"""Configuration constants for the maze generation and solving system."""

from typing import Dict, Tuple

# Four-neighbourhood moves in (row, column) form: up, down, left, right.
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

# Cell encoding used throughout the project: 0 = open path, 1 = wall.
PATH_VALUE: int = 0
WALL_VALUE: int = 1

# Default starting points per generation algorithm (row, column).
DEFAULT_START_POINTS: Dict[str, Tuple[int, int]] = {
    "dfs": (0, 0),
    "prim": (1, 1),
}

GENERATOR_ALGORITHMS: Tuple[str, ...] = ("dfs", "prim")
SOLVER_ALGORITHMS: Tuple[str, ...] = ("dfs", "bfs", "astar")

# Alternative spellings accepted for algorithm names.
ALGORITHM_ALIASES: Dict[str, str] = {
    "a*": "astar",
    "a-star": "astar",
    "a_star": "astar",
}

DEFAULT_ITERATIONS: int = 3

# Upper bound on the number of cells a generated maze may contain.
MAX_MAZE_CELLS: int = 2_000_000

JSON_EXTENSION: str = ".json"
NPY_EXTENSION: str = ".npy"

# Complexity level thresholds applied to the complexity score.
COMPLEXITY_HIGH_THRESHOLD: float = 15.0
COMPLEXITY_MEDIUM_THRESHOLD: float = 7.0
