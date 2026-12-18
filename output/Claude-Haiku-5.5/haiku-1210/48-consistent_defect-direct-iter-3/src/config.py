"""Central configuration for the maze project."""

# Cell encoding used by every maze matrix in the project.
PATH_VALUE = 0
WALL_VALUE = 1

# Default starting coordinates ([row, column]) per generator.
DFS_DEFAULT_START = (0, 0)
PRIM_DEFAULT_START = (1, 1)

# Upper bound on the number of matrix entries accepted for generation.
MAX_MAZE_CELLS = 4_000_000

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")
DEFAULT_COMPARISON_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 5

# Accepted spellings for algorithm names.
ALGORITHM_ALIASES = {
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}

# Complexity score thresholds: score < first -> Easy, score < second -> Medium, else Hard.
COMPLEXITY_THRESHOLDS = (30.0, 50.0)
