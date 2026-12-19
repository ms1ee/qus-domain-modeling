"""Central configuration for the maze generation and solving project."""

# Default starting coordinates ([row, column]) for each generator.
DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

# Default maze size used by examples (rows, columns).
DEFAULT_MAZE_SIZE = (21, 21)

# Cell values used throughout the project.
PATH_VALUE = 0   # open path cell
WALL_VALUE = 1   # wall cell

# Supported algorithm names.
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_COMPARISON_ALGORITHMS = ("dfs", "bfs", "astar")

# Performance analysis defaults.
DEFAULT_ITERATIONS = 3
MIN_ITERATIONS = 1

# Complexity difficulty thresholds: (upper bound exclusive, label).
DIFFICULTY_THRESHOLDS = ((15.0, "Easy"), (25.0, "Medium"), (35.0, "Hard"))
EXPERT_LABEL = "Expert"

# Data file format.
JSON_FORMAT_NAME = "maze-matrix"
JSON_FORMAT_VERSION = 1
