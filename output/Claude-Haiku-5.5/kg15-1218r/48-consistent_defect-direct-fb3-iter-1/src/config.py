"""Central configuration constants for the maze project."""

# Maze conventions: 0 = passable path, 1 = wall.
PATH_VALUE = 0
WALL_VALUE = 1

# Smallest maze dimension accepted by the generators.
MIN_MAZE_SIZE = 3

# Default starting points for each generator (both are passable cells).
DEFAULT_DFS_START = (0, 0)
DEFAULT_PRIM_START = (1, 1)

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Performance analysis settings.
DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000

# Data management settings.
JSON_INDENT = 2
SUPPORTED_SAVE_EXTENSIONS = (".json", ".npy")
SUPPORTED_LOAD_EXTENSIONS = (".json", ".npy")

# Difficulty thresholds applied to the complexity score (percent of open cells
# that lie on the solution path). Scores at or above the last threshold are
# reported as "expert".
DIFFICULTY_LEVELS = ((10.0, "easy"), (20.0, "medium"), (30.0, "hard"))
