"""Global configuration constants for the maze project."""

import os

# Maze cell values, following the PRD data format: 1 is a path, 0 is a wall.
PATH_VALUE = 1
WALL_VALUE = 0

# Default start points for each generator (row, column).
DEFAULT_DFS_START = [0, 0]
DEFAULT_PRIM_START = [1, 1]

# Smallest allowed maze dimension (rows or columns).
MIN_MAZE_SIZE = 3

# Neighbour offsets as (row delta, column delta): up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_COMPARE_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 3

# Complexity difficulty thresholds: (upper bound of score, label).
DIFFICULTY_THRESHOLDS = ((10.0, "easy"), (20.0, "medium"), (30.0, "hard"))
DEFAULT_DIFFICULTY = "expert"

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVALUATION_INPUT_DIR = os.path.join(PROJECT_ROOT, "evaluation", "inputs")
DISCONNECTED_MAZE_PATH = os.path.join(EVALUATION_INPUT_DIR, "disconnected_maze.npy")
