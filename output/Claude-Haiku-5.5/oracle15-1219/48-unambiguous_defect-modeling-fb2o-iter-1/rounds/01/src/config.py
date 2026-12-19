"""Global configuration constants and small shared helpers for the maze project."""

# Cell encoding used by every maze matrix in the project.
PATH_VALUE = 0
WALL_VALUE = 1

# Four-connected moves expressed as (row_delta, column_delta).
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_START_POINT = [0, 0]
DEFAULT_ITERATIONS = 5
MAX_MAZE_SIZE = 500

MAZE_DATA_SUFFIX = ".npy"
METADATA_SUFFIX = ".json"

GENERATION_ALGORITHMS = ("dfs", "prim")
SEARCH_ALGORITHMS = ("dfs", "bfs", "astar")

# Complexity score thresholds: (upper bound exclusive, level name).
DIFFICULTY_THRESHOLDS = ((30.0, "Easy"), (60.0, "Medium"), (90.0, "Hard"))
EXPERT_LEVEL = "Expert"


def normalize_algorithm_name(name):
    """Return a canonical lower-case algorithm name ("A*" -> "astar").

    Raises:
        TypeError: if the name is not a string.
    """
    if not isinstance(name, str):
        raise TypeError(f"algorithm name must be a string, got {type(name).__name__}")
    return name.strip().lower().replace("*", "star")
