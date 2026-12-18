"""Central configuration for the maze project."""

PATH_VALUE = 0
WALL_VALUE = 1

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_START_POINTS = {
    "dfs": (0, 0),
    "prim": (1, 1),
}

JSON_EXTENSION = ".json"
NPY_EXTENSION = ".npy"

# Complexity score thresholds: score < first -> "Easy", score < second -> "Medium", otherwise "Hard".
DIFFICULTY_THRESHOLDS = (5.0, 10.0)

DEFAULT_RANDOM_SEED = None
