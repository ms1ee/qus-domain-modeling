"""Central configuration for the maze project."""

# Cell encoding used across the whole project.
PATH_VALUE = 0
WALL_VALUE = 1

# Four-connected moves as (row_delta, col_delta): up, down, left, right.
MOVE_DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))

# Default start points for each generator.
DEFAULT_START_POINTS = {"dfs": (0, 0), "prim": (1, 1)}

SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")

DEFAULT_ITERATIONS = 3
MAX_ITERATIONS = 1000

# JSON file format used by the data manager.
JSON_FORMAT_NAME = "maze-json"
JSON_FORMAT_VERSION = 1

# Complexity scoring parameters.
COMPLEXITY_WEIGHTS = {
    "path_ratio": 0.7,
    "branch_density": 0.3,
    "branch_density_scale": 4.0,
}
# (minimum score, label) evaluated from highest to lowest.
DIFFICULTY_THRESHOLDS = ((40.0, "Hard"), (20.0, "Medium"), (0.0, "Easy"))

TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V) worst case, near-linear with a good heuristic",
}

SPACE_COMPLEXITY = {
    "dfs": "O(V) for the explicit stack and visited matrix",
    "bfs": "O(V) for the queue, parent map and visited set",
    "astar": "O(V) for the open heap, scores and closed set",
}


def get_config():
    """Return the main configuration values as a dictionary."""
    return {
        "path_value": PATH_VALUE,
        "wall_value": WALL_VALUE,
        "move_directions": MOVE_DIRECTIONS,
        "default_start_points": dict(DEFAULT_START_POINTS),
        "supported_generators": SUPPORTED_GENERATORS,
        "supported_solvers": SUPPORTED_SOLVERS,
        "default_iterations": DEFAULT_ITERATIONS,
        "json_format_name": JSON_FORMAT_NAME,
        "json_format_version": JSON_FORMAT_VERSION,
    }
