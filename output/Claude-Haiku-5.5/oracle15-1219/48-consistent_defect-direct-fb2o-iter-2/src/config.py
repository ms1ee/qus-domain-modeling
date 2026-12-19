"""Configuration constants shared across the maze system."""

# Cell values: 0 is an open path, 1 is a wall.
WALL = 1
PATH = 0

# Four-neighbourhood as (row_delta, col_delta): up, down, left, right.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_DFS_START = (0, 0)
DEFAULT_PRIM_START = (1, 1)

# Upper bound on the number of matrix elements accepted for generation.
MAX_MAZE_CELLS = 4_000_000

DEFAULT_ITERATIONS = 3

# A* is recommended over BFS when it explores at most this fraction of BFS nodes.
A_STAR_EFFICIENCY_RATIO = 0.8

# (upper score bound exclusive, label)
DIFFICULTY_LEVELS = (
    (25.0, "easy"),
    (50.0, "medium"),
    (75.0, "hard"),
    (100.0, "expert"),
)

DATA_FORMAT_VERSION = 1
