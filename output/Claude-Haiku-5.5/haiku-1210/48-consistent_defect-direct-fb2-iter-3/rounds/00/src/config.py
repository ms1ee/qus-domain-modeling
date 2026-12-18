"""Project-wide configuration constants and small shared lookups.

Maze convention used throughout the project:
    0 -> open path cell
    1 -> wall
"""

WALL = 1
PATH = 0
MAZE_VALUES = (PATH, WALL)

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

# DFS generation works on a cell grid whose cells sit at even coordinates,
# so the default origin is the top-left corner [0, 0].
DEFAULT_DFS_START = (0, 0)
# PRIM generation works on a cell grid whose cells sit at odd coordinates,
# so the default origin is [1, 1].
DEFAULT_PRIM_START = (1, 1)

DEFAULT_MAZE_SIZE = 21
DEFAULT_ITERATIONS = 3
MAX_MAZE_DIMENSION = 4001

JSON_EXTENSION = ".json"
NPY_EXTENSION = ".npy"

ALGORITHM_ALIASES = {
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}

# Complexity score thresholds: score < first -> Easy, score < second -> Medium, else Hard.
DIFFICULTY_EASY_LIMIT = 20.0
DIFFICULTY_MEDIUM_LIMIT = 30.0


def normalize_algorithm(name, allowed):
    """Return the canonical lower-case algorithm name.

    Raises ValueError if the name is not a string or is not in ``allowed``.
    """
    if not isinstance(name, str):
        raise ValueError(
            f"algorithm name must be a string, got {type(name).__name__}"
        )
    key = name.strip().lower()
    key = ALGORITHM_ALIASES.get(key, key)
    if key not in allowed:
        raise ValueError(
            f"unsupported algorithm '{name}'; expected one of: {', '.join(allowed)}"
        )
    return key
