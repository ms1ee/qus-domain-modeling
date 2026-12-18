"""Central configuration for the maze generation and solving project."""

import numpy as np

# Cell encoding used throughout the project: 0 = passable path, 1 = wall.
PATH_VALUE = 0
WALL_VALUE = 1

# Data types of generated maze matrices.
DFS_MAZE_DTYPE = np.uint8
PRIM_MAZE_DTYPE = np.int32

# Default starting points for each generator (row, column).
DEFAULT_DFS_START = (0, 0)
DEFAULT_PRIM_START = (1, 1)

DEFAULT_MAZE_SIZE = (21, 21)
MAX_MAZE_CELLS = 4_000_000

# Four-neighbourhood moves: up, down, left, right (row, column).
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3

# Difficulty thresholds applied to the complexity score (0-100).
COMPLEXITY_THRESHOLDS = {"hard": 20.0, "medium": 10.0}

JSON_MATRIX_KEY = "maze_matrix"
