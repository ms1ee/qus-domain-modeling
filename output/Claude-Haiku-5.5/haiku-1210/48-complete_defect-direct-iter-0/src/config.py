"""Global configuration constants for the maze project."""

# Cell values in maze matrices: 1 = wall, 0 = open path.
WALL = 1
PATH = 0

# Supported algorithm names.
GENERATION_ALGORITHMS = ("dfs", "prim")
SOLVING_ALGORITHMS = ("dfs", "bfs", "astar")

# Default starting cell (cell coordinates, [row, column]).
DEFAULT_START_POINT = (0, 0)

# Default number of timing iterations for performance comparison.
DEFAULT_ITERATIONS = 3

# Default directory for saved mazes.
DEFAULT_SAVE_DIR = "mazes"

# File formats.
MAZE_FILE_SUFFIX = ".npy"
METADATA_FILE_SUFFIX = ".json"

# Four-neighbourhood moves as (row delta, column delta).
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

# Complexity score thresholds: (upper bound exclusive, label). Scores at or above
# the last bound are labelled "expert".
DIFFICULTY_LEVELS = ((25.0, "easy"), (50.0, "medium"), (75.0, "hard"))
