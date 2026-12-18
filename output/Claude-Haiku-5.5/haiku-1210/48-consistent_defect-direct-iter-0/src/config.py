"""Configuration constants for the maze project.

Conventions used across the project:
    * Maze matrices are 2-D numpy arrays indexed as [row, column].
    * Value 0 is a passable path cell, value 1 is a wall.
    * Coordinates are returned as lists of two Python ints: [row, column].
"""

import os

WALL_VALUE = 1
PATH_VALUE = 0

# Movement / wall directions: up, right, down, left (row, column offsets).
DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))

# Default starting points for the two generators.
DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)
PRIM_MIN_SIZE = 3

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")
SOLVER_ALIASES = {"a*": "astar", "a_star": "astar", "a-star": "astar"}

DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000

# Complexity difficulty thresholds: (minimum score, label), checked in order.
DIFFICULTY_THRESHOLDS = ((30.0, "Hard"), (15.0, "Medium"), (0.0, "Easy"))

NPY_EXTENSION = ".npy"
JSON_EXTENSION = ".json"

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVALUATION_INPUT_DIR = os.path.join(PROJECT_ROOT, "evaluation", "inputs")
