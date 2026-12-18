"""Configuration constants for the maze project.

Conventions:
    - Maze matrices are 2-D numpy arrays.
    - PATH (0) cells are passable, WALL (1) cells are blocked.
    - Coordinates use [row, column] order.
"""

PATH = 0
WALL = 1

DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_COMPARE_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 5

MAX_MAZE_DIMENSION = 1000

# (upper score bound, label); scores above the last bound are "expert".
DIFFICULTY_LEVELS = ((15.0, "easy"), (25.0, "medium"), (35.0, "hard"))
DIFFICULTY_TOP_LABEL = "expert"

JSON_EXTENSION = ".json"
NPY_EXTENSION = ".npy"
