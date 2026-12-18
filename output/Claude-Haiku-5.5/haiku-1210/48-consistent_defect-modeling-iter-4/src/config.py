"""Configuration management for the maze generation and solving project.

Conventions used across the project:
    * Maze matrices are 2D numpy arrays where 0 is an open path cell and 1 is a wall.
    * Coordinates use the [row, column] format.
"""

PATH_VALUE = 0
WALL_VALUE = 1

DEFAULT_DFS_START_POINT = [0, 0]
DEFAULT_PRIM_START_POINT = [1, 1]

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

# Up, down, left, right
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))

DEFAULT_ITERATIONS = 5
JSON_SUFFIX = ".json"
NPY_SUFFIX = ".npy"

# (upper bound of complexity score, label); scores at or above the last bound are "hard"
DIFFICULTY_THRESHOLDS = ((10.0, "easy"), (20.0, "medium"))
HARD_LABEL = "hard"

SPACE_COMPLEXITY = {
    "dfs": "O(V): explicit stack of pending nodes plus visited/parent maps; usually the lowest memory use",
    "bfs": "O(V): FIFO queue plus visited/parent maps; memory grows with the search frontier",
    "astar": "O(V): priority queue plus g-score/parent maps; overhead of heap operations",
}


def normalize_algorithm_name(name, supported):
    """Return the canonical lowercase algorithm name, or None if unsupported.

    Accepts variants such as "A*", "a_star" and "A-Star" for A*.
    """
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace("*", "star").replace("-", "").replace("_", "")
    return key if key in supported else None


def get_difficulty_level(score):
    """Map a complexity score to a difficulty label."""
    for limit, label in DIFFICULTY_THRESHOLDS:
        if score < limit:
            return label
    return HARD_LABEL


class Configuration:
    """Holds default settings used by the generator, solver and analysis modules."""

    def __init__(self, default_dfs_start_point=None, default_prim_start_point=None,
                 algorithm_settings=None):
        self.default_dfs_start_point = list(
            default_dfs_start_point if default_dfs_start_point is not None
            else DEFAULT_DFS_START_POINT)
        self.default_prim_start_point = list(
            default_prim_start_point if default_prim_start_point is not None
            else DEFAULT_PRIM_START_POINT)
        self.algorithm_settings = dict(algorithm_settings) if algorithm_settings else {
            "iterations": DEFAULT_ITERATIONS,
            "generators": list(SUPPORTED_GENERATORS),
            "solvers": list(SUPPORTED_SOLVERS),
        }

    def to_dict(self):
        """Return the configuration as a plain dictionary."""
        return {
            "default_dfs_start_point": list(self.default_dfs_start_point),
            "default_prim_start_point": list(self.default_prim_start_point),
            "algorithm_settings": dict(self.algorithm_settings),
        }
