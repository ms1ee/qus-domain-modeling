"""Central configuration constants for the maze project."""

import os

# Maze cell values: 0 = passable path, 1 = wall.
PATH_VALUE = 0
WALL_VALUE = 1

# Default start coordinates ([row, column]) for the generators.
DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

# 4-connected neighbour offsets: up, down, left, right.
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
SOLVER_DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}

DEFAULT_ITERATIONS = 3

DFS_MATRIX_DTYPE = "uint8"
PRIM_MATRIX_DTYPE = "int32"

# Difficulty thresholds based on path length (number of coordinates in the path).
COMPLEXITY_DIFFICULTY_LEVELS = ((20, "easy"), (60, "medium"), (150, "hard"))
EXPERT_DIFFICULTY = "expert"

JSON_EXTENSION = ".json"
NPY_EXTENSION = ".npy"
JSON_FORMAT_VERSION = 1

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVALUATION_INPUT_DIR = os.path.join(PROJECT_ROOT, "evaluation", "inputs")
DISCONNECTED_MAZE_PATH = os.path.join(EVALUATION_INPUT_DIR, "disconnected_maze.npy")
