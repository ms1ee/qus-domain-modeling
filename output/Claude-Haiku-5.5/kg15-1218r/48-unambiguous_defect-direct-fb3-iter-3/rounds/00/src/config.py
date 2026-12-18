"""Configuration constants for the maze project."""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WALL_VALUE = 1
PATH_VALUE = 0

DEFAULT_START_POINT = (0, 0)

MIN_MAZE_SIZE = 3
MAX_MAZE_SIZE = 1000

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")
ALGORITHM_ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}

# Four orthogonal directions: up, down, left, right (as (row, col) offsets)
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

MAZE_FILE_EXTENSION = ".npy"
METADATA_FILE_EXTENSION = ".json"

DEFAULT_EVALUATION_INPUT = os.path.join(
    PROJECT_ROOT, "evaluation", "inputs", "disconnected_maze.npy"
)

# Complexity scoring parameters
COMPLEXITY_SCALE = 300.0
DIFFICULTY_THRESHOLDS = ((25.0, "Easy"), (50.0, "Medium"), (75.0, "Hard"))
DEFAULT_DIFFICULTY = "Expert"
