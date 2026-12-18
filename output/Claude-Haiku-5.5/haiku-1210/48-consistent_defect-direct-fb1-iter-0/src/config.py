"""Configuration constants shared across the maze project.

Conventions used throughout the project:
- Maze matrices are 2-D numpy arrays where 0 denotes a passable path cell
  and 1 denotes a wall.
- Coordinates are always [row, column] lists of Python ints.
- Paths returned by the solvers are lists of [row, column] coordinates.
"""

PATH_VALUE = 0
WALL_VALUE = 1

DFS_DEFAULT_START = [0, 0]
PRIM_DEFAULT_START = [1, 1]

DFS_MAZE_DTYPE = "uint8"
PRIM_MAZE_DTYPE = "int32"

GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

ALGORITHM_LABELS = {
    "dfs": "DFS",
    "bfs": "BFS",
    "astar": "A*",
    "prim": "PRIM",
}

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "prim": "prim",
}

# Neighbour offsets as (row delta, column delta): up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

MIN_MAZE_SIZE = 1
MIN_PRIM_MAZE_SIZE = 3

DEFAULT_ITERATIONS = 3

# Complexity score thresholds: score < limit -> label.
DIFFICULTY_THRESHOLDS = ((15.0, "easy"), (25.0, "medium"), (35.0, "hard"))
EXPERT_LABEL = "expert"

JSON_INDENT = 2
