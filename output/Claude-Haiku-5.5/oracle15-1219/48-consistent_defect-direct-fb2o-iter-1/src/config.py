"""Project-wide configuration constants and small helpers.

Maze convention used throughout the project:
    1 -> wall
    0 -> open cell (path)
"""

WALL = 1
OPEN = 0

MIN_MAZE_SIZE = 3
DEFAULT_DFS_START = (0, 0)
DEFAULT_PRIM_START = (1, 1)
DEFAULT_ITERATIONS = 3

GENERATOR_ALGORITHMS = ("dfs", "prim")
SOLVER_ALGORITHMS = ("dfs", "bfs", "astar")

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "prim": "prim",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}

JSON_EXTENSION = ".json"
NPY_EXTENSION = ".npy"

# Difficulty thresholds applied to the complexity score (percentage based).
COMPLEXITY_EASY_THRESHOLD = 20.0
COMPLEXITY_MEDIUM_THRESHOLD = 10.0


def normalize_algorithm_name(name, allowed):
    """Return the canonical lower-case algorithm name.

    Raises:
        TypeError: if name is not a string.
        ValueError: if the algorithm is unknown or not allowed.
    """
    if not isinstance(name, str):
        raise TypeError(f"algorithm name must be a string, got {type(name).__name__}")
    key = name.strip().lower().replace(" ", "")
    canonical = ALGORITHM_ALIASES.get(key)
    if canonical is None or canonical not in allowed:
        raise ValueError(
            f"unsupported algorithm {name!r}; expected one of {list(allowed)}"
        )
    return canonical
