"""Central configuration constants for the maze project.

Conventions used throughout the project:
    * Coordinates are always [row, column] pairs.
    * Maze matrices are 2-D numpy arrays where 0 marks a passable path cell
      and 1 marks a wall cell.
"""

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1

DFS_DTYPE = np.uint8
PRIM_DTYPE = np.int32

MIN_MAZE_DIMENSION = 3

DEFAULT_GENERATION_START = {
    "dfs": (0, 0),
    "prim": (1, 1),
}

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Index order: 0 = up, 1 = down, 2 = left, 3 = right
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_ITERATIONS = 3

COMPLEXITY_WEIGHT_DENSITY = 0.6
COMPLEXITY_WEIGHT_JUNCTION = 0.4

# (upper bound of score, label); scores at or above the last bound are "Expert"
DIFFICULTY_THRESHOLDS = (
    (15.0, "Easy"),
    (25.0, "Medium"),
    (35.0, "Hard"),
)
DIFFICULTY_TOP_LABEL = "Expert"
