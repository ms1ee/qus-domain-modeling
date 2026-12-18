"""Unified pathfinding facade over DFS, BFS and A* solvers."""

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.dfs_solver import DFSSolver
from algorithms.grid_utils import check_in_bounds, normalize_point
from maze_validator import MazeValidator

ALGORITHM_ALIASES = {
    "dfs": "dfs",
    "bfs": "bfs",
    "astar": "astar",
    "a*": "astar",
    "a_star": "astar",
    "a-star": "astar",
}


def normalize_algorithm(name):
    """Map an algorithm name (case-insensitive, with aliases) to its key.

    Returns "dfs", "bfs" or "astar", or None if the name is unsupported.
    """
    if not isinstance(name, str):
        return None
    key = name.strip().lower().replace(" ", "")
    return ALGORITHM_ALIASES.get(key)


class PathFinder:
    """Solves mazes with the algorithm named by the caller.

    Attributes:
        heuristic: heuristic used by A* ("manhattan" or "euclidean").
        last_result: dict returned by the most recent solve call.
    """

    SOLVERS = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}

    def __init__(self, heuristic="manhattan"):
        self.heuristic = heuristic
        self.last_result = None
        self._validator = MazeValidator()

    def _make_solver(self, name):
        if name == "astar":
            return AStarSolver(self.heuristic)
        return self.SOLVERS[name]()

    def _failure(self, algorithm, message):
        return {
            "found_solution": False,
            "path": [],
            "explored_nodes_count": 0,
            "path_length": 0,
            "search_time": 0.0,
            "algorithm": algorithm,
            "error": message,
        }

    def solve(self, algorithm, maze_matrix, start_point, end_point):
        """Find a path from start_point to end_point.

        Args:
            algorithm: "dfs", "bfs" or "astar" (aliases such as "A*" are accepted).
            maze_matrix: numpy.ndarray with 0 (open) and 1 (wall).
            start_point: [row, col].
            end_point: [row, col].

        Returns:
            dict with keys found_solution (bool), path (list of [row, col]),
            explored_nodes_count (int), path_length (int), search_time (float),
            algorithm (str) and error (str or None).
        """
        name = normalize_algorithm(algorithm)
        if name is None:
            return self._failure(
                algorithm,
                f"unsupported algorithm {algorithm!r}; choose from dfs, bfs, astar (A*)",
            )
        errors = self._validator.validate_matrix(maze_matrix)
        if errors:
            return self._failure(name, "; ".join(errors))

        try:
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
            check_in_bounds(start, maze_matrix.shape, "start_point")
            check_in_bounds(end, maze_matrix.shape, "end_point")
        except (TypeError, ValueError) as exc:
            return self._failure(name, str(exc))

        if maze_matrix[start] != 0:
            return self._failure(name, "start_point is a wall (value 1)")
        if maze_matrix[end] != 0:
            return self._failure(name, "end_point is a wall (value 1)")

        result = self._make_solver(name).search(maze_matrix, start, end)
        self.last_result = {
            "found_solution": bool(result.found),
            "path": [[int(r), int(c)] for r, c in result.path],
            "explored_nodes_count": int(result.nodes_explored),
            "path_length": int(result.path_length),
            "search_time": float(result.search_time),
            "algorithm": name,
            "error": None,
        }
        return self.last_result
